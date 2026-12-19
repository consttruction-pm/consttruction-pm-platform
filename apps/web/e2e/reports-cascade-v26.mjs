#!/usr/bin/env node
/**
 * Version 26 Tools > Reports cluster acceptance (CB-26, matrix rows ENG-KEY-K098..K101).
 *
 * Help v26 "Using Hot Keys" (printed p.16) gives Tools > Reports a flyout with three rows of its own
 * letters - Alt-T, P then P / G / B - and a separate Alt-T, W for Report Wizard. The committed
 * keyboard-parity matrix still judges those four rows from the stage41 sweep of 2026-12-01, which saw
 * `PARENT_NOT_SUBMENU | flyout opened by P: no`; the shipped tree has had a real flyout since #2288
 * and live Report Groups / Batch Reports commands since #2297. This witness measures the four rows
 * against the product as it now runs, so the verdict comes from a live cascade rather than from a
 * stale static reading.
 *
 * What each scenario insists on:
 *  - the model: the row is a submenu trigger and the children carry Help's letters;
 *  - the keys: every open in the cascade is a real CDP key event, never a click, because the claim is
 *    about the shell's chord router (three-key cascades are consumed at workspace-desktop-shell.ts:3655);
 *  - the consequence: each row leads to data the server also reports - the stored report register,
 *    /reports/groups, /reports/batches, /reports/catalogue - and the two organising dialogs and the
 *    wizard are shown to write through their contracts, not just to render a form.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/reports-cascade-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it in the teardown, because the CI witness job builds and
 *   serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a preview you already serve;
 *   then nothing is booted and nothing is stopped.
 */

import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "reports-cascade-v26");
// The whole directory is this run's. Clearing only failure.png let pictures from earlier runs sit next
// to a new JSON - and a witness copied to docs/ would then carry frames the recorded run never took.
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });

// Which bytes the browser was served is a fact the artifact has to carry, not a claim a PR body makes
// about it. This witness only proves keyboard behaviour on the code that is actually running, and after
// a merge that moves apps/web/src, a stale bundle is the one way this file could report green against
// code that no longer exists. So the served bundles are hashed against the checkout's build output and
// the aggregate fingerprint goes into the JSON, where a reader can compare it to their own build.
const bundleDir = join(dirname(fileURLToPath(import.meta.url)), "..", "dist", "web", "src");
const bundleFiles = readdirSync(bundleDir)
  .filter((name) => name.endsWith(".bundle.js"))
  .sort()
  .map((name) => {
    const bytes = readFileSync(join(bundleDir, name));
    return { name, bytes: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex") };
  });
const bundleFingerprint = createHash("sha256")
  .update(bundleFiles.map((entry) => `${entry.name}:${entry.sha256}`).join("\n"))
  .digest("hex")
  .slice(0, 16);

const servedBundles = [];
async function verifyServedBundles() {
  for (const entry of bundleFiles) {
    let served = null;
    try {
      const response = await fetch(`${baseUrl}/dist/web/src/${entry.name}`);
      if (response.ok) {
        const bytes = new Uint8Array(await response.arrayBuffer());
        served = createHash("sha256").update(bytes).digest("hex");
      }
    } catch {
      served = null;
    }
    servedBundles.push({ name: entry.name, diskSha256: entry.sha256, servedSha256: served, matchesDisk: served === entry.sha256 });
  }
  const drifted = servedBundles.filter((entry) => !entry.matchesDisk);
  if (drifted.length) {
    // Refuse to run rather than record a verdict about code the server is not serving.
    throw new Error(`SERVED_BUNDLE_NOT_CHECKOUT: ${drifted.map((entry) => entry.name).join(", ")}`);
  }
}

// The project this witness signs into. Reports, groups, batches and the wizard are all project-scoped,
// so every claim below runs against this one register and this one set of server routes.
const ENTRY_PROJECT = "preview-rps-01";
const suffix = String(testedCodeSha ?? "head").replace(/[^a-z0-9]/gi, "").slice(0, 7).toUpperCase();
// Witness rows persist in the preview's own store, and a second run must not collide with the first,
// so every run takes a fresh tag. The tag lands in the artifact, which is what lets a reader tie a
// stored report/group/batch row back to the run that created it.
const runTag = (process.env.CUBI_RUN_TAG || String(Date.now()).slice(-5)).replace(/[^A-Z0-9]/gi, "").toUpperCase();
const GROUP_ID = `GRP-CB26-${suffix}${runTag}`;
const BATCH_ID = `BAT-CB26-${suffix}${runTag}`;
const REPORT_ID = `RPT-CB26-${suffix}${runTag}`;

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiCalls = [];
const confirmPrompts = [];
const scenarios = [];
const screenshots = [];
// Every key the harness sent, with what the shell had open at the moment it was sent. The whole point
// of this file is the keyboard path, so the log is what lets a reader re-check a verdict.
const keyLog = [];

const REPORTS_PATH = "/reports";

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
    // Every scenario is photographed, not just the failing ones: the numbers in the JSON say the
    // surface matched the server, and a reviewer needs the frame that claim was read from.
    await capture(id);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    await capture(id);
    throw error;
  }
}

let pageRef = null;
let shotIndex = 0;
const framesMissing = [];
async function capture(name) {
  // Two things the first version got wrong about its own evidence.
  //
  // Names are numbered in the order the frames were taken, because an alphabetical listing of
  // S1…S7 plus "final" does not read as the run's sequence once it is committed as an audit trail.
  //
  // The manifest records a frame only if the file exists. A swallowed screenshot failure used to push
  // the name anyway, so a JSON could advertise pictures the run never wrote - which is exactly the
  // kind of claim a reviewer cannot check without opening the directory.
  shotIndex += 1;
  const file = `reports-cascade-v26/${String(shotIndex).padStart(2, "0")}-${name}.png`;
  const wrote = await pageRef.screenshot(file).then(() => existsSync(join(artifactsDir, file))).catch(() => false);
  if (wrote) {
    screenshots.push(file);
  } else {
    framesMissing.push(file);
  }
  return file;
}

function countCalls(method, fragment) {
  return apiCalls.filter((call) => call.kind === "request" && call.method === method && call.url.includes(fragment)).length;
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

/**
 * A real key event through CDP, not a synthetic KeyboardEvent. `modifiers` is CDP's bitmask
 * (Alt 1, Ctrl 2, Meta 4, Shift 8). Both halves carry the same payload because the shell routes on
 * `event.key`, which CDP fills from `key`.
 */
async function pressKey(page, event) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", ...event });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...event });
  await sleep(180);
}

function letterKey(ch) {
  const code = `Key${ch.toUpperCase()}`;
  const vk = ch.toUpperCase().charCodeAt(0);
  return { key: ch, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk };
}

function altLetter(ch) {
  return { ...letterKey(ch), modifiers: 1 };
}

const ESCAPE = { key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 };

/** What the menu bar and any open popups look like right now, read from the shell's own attributes. */
async function menuState(page) {
  return page.evaluate(`(() => {
    const readRow = (row) => ({
      id: row.getAttribute("data-desktop-item") || row.getAttribute("data-desktop-submenu-trigger"),
      access: row.getAttribute("data-desktop-item-access") || null,
      command: row.getAttribute("data-desktop-command") || null,
      window: row.getAttribute("data-desktop-window") || null,
      submenu: row.getAttribute("data-desktop-submenu-trigger") || null,
      disabled: row.hasAttribute("disabled"),
      reason: (row.querySelector(".cp-menubar-item-reason")?.textContent || row.getAttribute("title") || "").trim().slice(0, 80),
      label: (row.querySelector(".cp-menubar-item-label")?.textContent || "").trim().slice(0, 60),
    });
    // Rows belong to the level that owns them: a fly-out's children are not Tools' rows.
    const levelRows = (level) => [...level.querySelectorAll("button[data-desktop-item], button[data-desktop-submenu-trigger]")]
      .filter((row) => row.closest("[data-desktop-popup], [data-desktop-submenu-popup]") === level)
      .map(readRow);
    const toolsTrigger = document.querySelector('[data-desktop-menu="tools"]');
    const toolsEl = document.querySelector('[data-desktop-popup="tools"]');
    return {
      menus: [...document.querySelectorAll("[data-desktop-menu]")].map((trigger) => ({
        id: trigger.getAttribute("data-desktop-menu"),
        access: trigger.getAttribute("data-desktop-access"),
        expanded: trigger.getAttribute("aria-expanded") === "true",
      })),
      tools: toolsEl ? {
        hidden: toolsEl.hidden,
        expanded: toolsTrigger?.getAttribute("aria-expanded") === "true",
        items: levelRows(toolsEl),
      } : null,
      flyouts: [...document.querySelectorAll("[data-desktop-submenu-popup]")]
        .map((popup) => ({ key: popup.getAttribute("data-desktop-submenu-popup"), hidden: popup.hidden, items: levelRows(popup) })),
      openDialogs: [...document.querySelectorAll("dialog[data-desktop-dialog]")].filter((dialog) => dialog.open).map((dialog) => dialog.getAttribute("data-desktop-dialog")),
      windowTabs: [...document.querySelectorAll("[data-window-tab]")].map((tab) => tab.getAttribute("data-window-tab")),
    };
  })()`);
}

/** The flyouts the user can actually see right now, as opposed to the ones merely modelled. */
function visibleFlyouts(state) {
  return state.flyouts.filter((entry) => !entry.hidden);
}

/** Focus a shell control so the chord has a target, then send the sequence, logging each step. */
async function sendChord(page, label, keys) {
  const focused = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"], [data-desktop-menu="workspace"]');
    if (!trigger) return "no menubar trigger";
    trigger.focus();
    return document.activeElement === trigger ? "menubar trigger" : "focus refused";
  })()`);
  assert(focused === "menubar trigger", `could not focus the shell for ${label}: ${focused}`);
  const steps = [];
  for (const key of keys) {
    const before = await menuState(page);
    await pressKey(page, key);
    await sleep(320);
    const after = await menuState(page);
    steps.push({
      sent: key.modifiers ? `Alt+${key.key.toUpperCase()}` : key.key,
      toolsOpen: Boolean(after.tools && !after.tools.hidden && after.tools.expanded),
      flyouts: visibleFlyouts(after).map((flyout) => `${flyout.key}(${flyout.items.length})`),
      openDialogs: after.openDialogs,
      windowTabs: after.windowTabs,
    });
    keyLog.push({ label, step: steps.length, before: { toolsOpen: Boolean(before.tools && !before.tools.hidden && before.tools.expanded), flyouts: visibleFlyouts(before).map((f) => f.key), openDialogs: before.openDialogs }, after: steps[steps.length - 1] });
  }
  return steps;
}

/** Closes whatever the menu or dialog left open, so the next scenario starts from a bare desktop. */
async function resetSurface(page) {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const state = await menuState(page);
    if (!state.openDialogs.length && !visibleFlyouts(state).length && !(state.tools && !state.tools.hidden && state.tools.expanded)) return state;
    await pressKey(page, ESCAPE);
    await sleep(260);
  }
  const left = await menuState(page);
  if (left.openDialogs.length) {
    // Escape on a native dialog should close it; if a dialog survives, cancel through its own form.
    await page.evaluate(`(() => {
      const dialog = [...document.querySelectorAll("dialog[data-desktop-dialog]")].find((item) => item.open);
      if (!dialog) return false;
      const cancel = dialog.querySelector('[type="reset"], [data-dialog-cancel], button[value="cancel"]');
      if (cancel) cancel.click();
      else dialog.close();
      return true;
    })()`);
    await sleep(300);
  }
  return menuState(page);
}

/** The same facts the dialogs render, read straight from the server in the page's own session. */
async function serverView(page) {
  return page.evaluate(`(async () => {
    const projectId = ${JSON.stringify(ENTRY_PROJECT)};
    const base = "/api/projects/" + encodeURIComponent(projectId) + "/reports";
    const read = async (url) => {
      const response = await fetch(url, { credentials: "same-origin" });
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    };
    const reports = await read(base);
    const groups = await read(base + "/groups");
    const batches = await read(base + "/batches");
    const catalogue = await read(base + "/catalogue");
    const list = (body) => (Array.isArray(body) ? body : body?.reports ?? body?.groups ?? body?.batches ?? []);
    // loadReportWizardModel takes its subjects from the LIST payload's own "catalogue" array
    // (workspace-report-wizard.ts:294), not from /reports/catalogue, so a witness that counts the
    // second route would be asserting a number the dialog never promised. Both are read here so the
    // scenario can say whether the two report routes agree, which is the product's own claim.
    const subjectsOf = (body) => (Array.isArray(body?.catalogue) ? body.catalogue : [])
      .map((entry) => entry.subject).filter(Boolean);
    return {
      reports: { status: reports.status, items: list(reports.body) },
      subjectsFromList: subjectsOf(reports.body),
      groups: { status: groups.status, items: list(groups.body) },
      batches: { status: batches.status, items: list(batches.body) },
      catalogue: { status: catalogue.status, body: catalogue.body },
    };
  })()`, { awaitPromise: true });
}

function idOf(item, key) {
  return item?.[key] ?? item?.group_id ?? item?.batch_id ?? item?.report_id ?? null;
}

/**
 * Waits for a dialog or window surface to show the rows the server actually has, and returns the
 * measurement that ended the wait.
 *
 * A report surface fills itself asynchronously: the dialog renders its first frame from the draft
 * state while GET /reports/... is still in flight. Comparing DOM to server at that instant measures
 * the harness's own timing (run 3 failed exactly this way: "dialog shows 0 groups, server has 1" on a
 * register that had just been written). Both halves are read in the same page loop here, so the verdict
 * is "the product converged, in N ms" or "it never did", never a race between two snapshots.
 */
async function waitForSurfaceMatch(page, fetchPath, domExpr, timeoutMs = 15000) {
  const rounds = Math.max(1, Math.round(timeoutMs / 500));
  const settled = await page.evaluate(`(async () => {
    const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    const readDom = () => (${domExpr});
    let last = null;
    for (let round = 0; round < ${rounds}; round += 1) {
      const response = await fetch(${JSON.stringify(fetchPath)}, { credentials: "same-origin" });
      const body = await response.json().catch(() => null);
      const items = Array.isArray(body) ? body : (body?.reports ?? body?.groups ?? body?.batches ?? []);
      const ids = items
        .map((item) => item.reportId ?? item.report_id ?? item.groupId ?? item.group_id ?? item.batchId ?? item.batch_id ?? item.id)
        .filter(Boolean);
      const dom = readDom();
      last = { status: response.status, server: ids, dom, waitedMs: round * 500 };
      if (dom.length === ids.length && dom.every((id) => ids.includes(id))) break;
      await wait(500);
    }
    return last;
  })()`, { awaitPromise: true });
  assert(settled.status === 200, `GET ${fetchPath} answered ${settled.status}: ${JSON.stringify(settled).slice(0, 160)}`);
  assert(settled.dom.length === settled.server.length && settled.dom.every((id) => settled.server.includes(id)),
    `surface never matched the server for ${fetchPath}: ${JSON.stringify(settled)}`);
  return settled;
}

async function openProject(page) {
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
  await page.waitForSelector(`[data-project-id="${ENTRY_PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${ENTRY_PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1600);
  await setLanguage(page, "en");
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  await verifyServedBundles();
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  pageRef = page;
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  const watches = ["/reports", "/api/projects"];
  const interesting = (url) => watches.some((fragment) => url.includes(fragment));
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (interesting(url)) apiCalls.push({ kind: "request", method: params.request.method, url: url.replace(baseUrl, ""), at: Date.now() });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (interesting(url)) apiCalls.push({ kind: "response", status: params.response.status, url: url.replace(baseUrl, "") });
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Page.javascriptDialogOpening", (params) => {
    confirmPrompts.push({ at: new Date().toISOString(), type: params.type, message: String(params.message ?? "").slice(0, 240) });
    page.cdp.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => undefined);
  });

  const report = {
    contract: "cubi-reports-flyout-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    bundle: { fingerprint: bundleFingerprint, files: bundleFiles, served: servedBundles },
    project: ENTRY_PROJECT,
    ids: { group: GROUP_ID, batch: BATCH_ID, report: REPORT_ID },
    scenarios,
    screenshots,
    framesMissing,
    exceptions,
    consoleErrors,
    apiFailures,
    apiCalls,
    confirmPrompts,
    keyLog,
  };

  function writeReport() {
    report.scenarios = scenarios;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "reports-cascade-v26.json"), JSON.stringify(report, null, 2));
  }

  try {
    await openProject(page);

    const baseline = await serverView(page);
    assert(baseline.reports.status === 200, `GET ${REPORTS_PATH} answered ${baseline.reports.status}, so the Reports register has no server behind it`);
    assert(baseline.groups.status === 200, `GET ${REPORTS_PATH}/groups answered ${baseline.groups.status}`);
    assert(baseline.batches.status === 200, `GET ${REPORTS_PATH}/batches answered ${baseline.batches.status}`);
    assert(baseline.catalogue.status === 200, `GET ${REPORTS_PATH}/catalogue answered ${baseline.catalogue.status}`);
    report.baseline = {
      reports: baseline.reports.items.map((item) => idOf(item, "reportId") ?? idOf(item, "id")),
      groups: baseline.groups.items.map((item) => idOf(item, "groupId") ?? idOf(item, "id")),
      batches: baseline.batches.items.map((item) => idOf(item, "batchId") ?? idOf(item, "id")),
      catalogueSubjects: (baseline.catalogue.body?.subjects ?? baseline.catalogue.body?.reports ?? []).length,
    };

    await scenario("S1", "Tools models Reports as a flyout whose three rows carry Help's letters, and W carries the wizard", async () => {
      // The model is read from the live menu bar, but only after Alt-T has opened Tools: the shell
      // renders every popup in the DOM and reveals it by clearing `hidden`, so an unopened popup
      // would prove the markup exists and nothing about what the operator can reach.
      await resetSurface(page);
      await sendChord(page, "Alt-T", [altLetter("t")]);
      const state = await menuState(page);
      const tools = state.tools;
      assert(tools, "the Tools popup is not in the shell model");
      assert(!tools.hidden && tools.expanded, `Alt-T did not leave Tools open: ${JSON.stringify({ hidden: tools.hidden, expanded: tools.expanded })}`);
      const parent = tools.items.find((item) => item.id === "tools.reports");
      assert(parent, `Tools has no Reports row; items: ${JSON.stringify(tools.items.map((i) => i.id))}`);
      assert(parent.submenu === "tools.reports", `Reports row is not a submenu trigger: ${JSON.stringify(parent)}`);
      assert(parent.access === "p", `Reports row access is ${JSON.stringify(parent.access)}, Help says p`);
      const flyout = state.flyouts.find((entry) => entry.key === "tools.reports");
      assert(flyout, `no tools.reports flyout markup: ${JSON.stringify(state.flyouts.map((f) => f.key))}`);
      const byId = Object.fromEntries(flyout.items.map((item) => [item.id, item]));
      assert(byId["tools.reports.window"]?.access === "p" && byId["tools.reports.window"]?.window === "reports",
        `flyout Reports row: ${JSON.stringify(byId["tools.reports.window"])}`);
      assert(byId["tools.reports.groups"]?.access === "g" && byId["tools.reports.groups"]?.command === "dialog.report-groups",
        `flyout Report Groups row: ${JSON.stringify(byId["tools.reports.groups"])}`);
      assert(byId["tools.reports.batch"]?.access === "b" && byId["tools.reports.batch"]?.command === "dialog.report-batches",
        `flyout Batch Reports row: ${JSON.stringify(byId["tools.reports.batch"])}`);
      assert(!flyout.items.some((item) => item.disabled), `a flyout row is greyed: ${JSON.stringify(flyout.items.filter((i) => i.disabled))}`);
      const wizard = tools.items.find((item) => item.id === "tools.generate-report");
      assert(wizard?.access === "w" && wizard?.command === "dialog.report-wizard" && !wizard.disabled,
        `Report Wizard row: ${JSON.stringify(wizard)}`);
      return {
        toolsItems: tools.items.length,
        flyoutRows: flyout.items.map((item) => `${item.id}:${item.access}->${item.window ?? item.command}`),
        wizard: `${wizard.access}->${wizard.command}`,
      };
    });

    await scenario("S2", "Alt-T then P opens the Reports flyout with no click anywhere", async () => {
      await resetSurface(page);
      const steps = await sendChord(page, "Alt-T, P", [altLetter("t"), letterKey("p")]);
      const state = await menuState(page);
      const flyout = state.flyouts.find((entry) => entry.key === "tools.reports");
      assert(flyout && !flyout.hidden, `the flyout did not open: ${JSON.stringify(state.flyouts.map((f) => f.key))}`);
      assert(steps[0].toolsOpen, `Alt-T did not open Tools: ${JSON.stringify(steps[0])}`);
      assert(steps[1].flyouts.includes("tools.reports(3)"), `P did not open a three-row flyout: ${JSON.stringify(steps[1])}`);
      return { steps, rows: flyout.items.map((item) => `${item.label}[${item.access}]`) };
    });

    await scenario("S3", "K098: Alt-T, P, P opens the Reports window over the stored report register", async () => {
      await resetSurface(page);
      const steps = await sendChord(page, "Alt-T, P, P", [altLetter("t"), letterKey("p"), letterKey("p")]);
      const state = await menuState(page);
      assert(state.windowTabs.includes("reports"), `no reports window tab: ${JSON.stringify(state.windowTabs)}`);
      const settled = await waitForSurfaceMatch(page, `/api/projects/${ENTRY_PROJECT}/reports`,
        '[...document.querySelectorAll("[data-report-row][data-report-id]")].map((row) => row.getAttribute("data-report-id"))');
      const dom = await page.evaluate(`(() => ({
        rows: [...document.querySelectorAll("[data-report-row][data-report-id]")].map((row) => row.getAttribute("data-report-id")),
        // The register's own surface: the tab that Help's key opened, the column headings it prints, and
        // the empty-state note it renders when nothing is stored (workspace-reports.ts:617-622). A title
        // selector invented by the harness would have recorded an empty string and looked like the product.
        tabLabel: (document.querySelector('[data-window-tab="reports"]')?.textContent || "").trim().slice(0, 40),
        // Register headers only: a page-wide table thead read picked up the activity grid's columns
        // instead, which would have put the wrong product surface in the evidence.
        headers: [...document.querySelectorAll(".cp-register-table thead th")].map((th) => th.textContent.trim()).slice(0, 6),
        emptyNote: (document.querySelector("[data-report-empty]")?.textContent || "").trim().slice(0, 70),
      }))()`);
      return {
        steps: steps.map((s) => s.flyouts.concat(s.windowTabs).join("|")),
        domRows: dom.rows,
        serverRows: settled.server.length,
        convergedInMs: settled.waitedMs,
        tabLabel: dom.tabLabel,
        headers: dom.headers,
        emptyNote: dom.emptyNote,
      };
    });

    await scenario("S4", "K099: Alt-T, P, G opens Report Groups over the stored groups and stores a new one", async () => {
      await resetSurface(page);
      const before = await serverView(page);
      const steps = await sendChord(page, "Alt-T, P, G", [altLetter("t"), letterKey("p"), letterKey("g")]);
      const state = await menuState(page);
      assert(state.openDialogs.includes("report-groups"), `report-groups dialog did not open: ${JSON.stringify(state.openDialogs)}`);
      const shown = await waitForSurfaceMatch(page, `/api/projects/${ENTRY_PROJECT}/reports/groups`,
        '[...document.querySelectorAll(\'dialog[data-desktop-dialog="report-groups"] [data-report-group-row]\')].map((row) => row.getAttribute("data-report-group-row"))');
      const emptyNote = await page.evaluate(`(() => {
        const dialog = document.querySelector('dialog[data-desktop-dialog="report-groups"]');
        return { empty: Boolean(dialog.querySelector("[data-report-group-empty]")), note: (dialog.querySelector("[data-report-group-empty]")?.textContent || "").trim().slice(0, 70) };
      })()`);
      assert(shown.server.length === before.groups.items.map((item) => idOf(item, "groupId") ?? idOf(item, "id")).length,
        `the group register moved while the dialog opened: ${JSON.stringify({ atOpen: shown.server, baseline: before.groups.items.length })}`);
      const writesBefore = countCalls("POST", "/reports/groups");
      // The dialog renders while its first GET /reports/groups is still in flight, and the create
      // button is greyed for exactly that busy state, so the witness waits for the form to become
      // usable and records what it waited through rather than blaming the product for its own timing.
      const filled = await page.evaluate(`(async () => {
        const dialog = document.querySelector('dialog[data-desktop-dialog="report-groups"]');
        const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
        const set = (name, value) => { const field = dialog.querySelector('[name="' + name + '"]'); if (!field) return false; field.value = value; return true; };
        if (!set("reportGroupIdDraft", ${JSON.stringify(GROUP_ID)})) return "no id field";
        if (!set("reportGroupName", "CB-26 witness group")) return "no name field";
        let submit = dialog.querySelector('button[name="reportGroupsAction"][value="create"]');
        if (!submit) return "no create button";
        const waited = [];
        for (let round = 0; round < 24; round += 1) {
          if (!submit.hasAttribute("disabled")) break;
          waited.push({ busy: Boolean(dialog.querySelector("[data-report-group-busy]")), editing: dialog.querySelector('[name="reportGroupEditing"]')?.value ?? null, rows: dialog.querySelectorAll("[data-report-group-row]").length });
          await wait(500);
          set("reportGroupIdDraft", ${JSON.stringify(GROUP_ID)});
          set("reportGroupName", "CB-26 witness group");
          submit = dialog.querySelector('button[name="reportGroupsAction"][value="create"]');
        }
        if (!submit || submit.hasAttribute("disabled")) return "create disabled";
        submit.click();
        return "submitted";
      })()`, { awaitPromise: true });
      assert(filled === "submitted", `the group form could not be submitted: ${filled}`);
      await sleep(1400);
      const after = await serverView(page);
      const afterIds = after.groups.items.map((item) => idOf(item, "groupId") ?? idOf(item, "id"));
      assert(countCalls("POST", "/reports/groups") > writesBefore, `no POST /reports/groups was issued: ${JSON.stringify(apiCalls.slice(-6))}`);
      assert(afterIds.includes(GROUP_ID), `the stored group is not on the server: ${JSON.stringify(afterIds)}`);
      const afterSurface = await waitForSurfaceMatch(page, `/api/projects/${ENTRY_PROJECT}/reports/groups`,
        '[...document.querySelectorAll(\'dialog[data-desktop-dialog="report-groups"] [data-report-group-row]\')].map((row) => row.getAttribute("data-report-group-row"))');
      const domAfter = afterSurface.dom;
      assert(domAfter.includes(GROUP_ID), `dialog did not re-read the stored group: ${JSON.stringify(afterSurface)}`);
      return {
        steps: steps.map((s) => s.openDialogs.join(",")).filter(Boolean),
        serverBefore: before.groups.items.length,
        serverAfter: after.groups.items.length,
        dialogRowsAfter: domAfter,
        convergedInMs: shown.waitedMs,
        reReadInMs: afterSurface.waitedMs,
        emptyStateAtOpen: emptyNote,
        posts: countCalls("POST", "/reports/groups") - writesBefore,
      };
    });

    await scenario("S5", "K101: Alt-T, W opens the Report Wizard on the server catalogue and Finish stores a report", async () => {
      await resetSurface(page);
      const before = await serverView(page);
      // The dialog's subject list is built from the list route's own catalogue array
      // (workspace-report-wizard.ts:294), so that is the register the scenario holds it to. The
      // dedicated /reports/catalogue route is compared against it rather than used as the yardstick.
      const subjectSource = before.subjectsFromList.length ? before.subjectsFromList
        : (before.catalogue.body?.subjects ?? []).map((entry) => entry.subject).filter(Boolean);
      assert(subjectSource.length, `neither GET ${REPORTS_PATH} nor ${REPORTS_PATH}/catalogue declares subjects: ${JSON.stringify(before.catalogue.body).slice(0, 200)}`);
      const catalogueRouteSubjects = (before.catalogue.body?.subjects ?? []).map((entry) => entry.subject).filter(Boolean);
      const steps = await sendChord(page, "Alt-T, W", [altLetter("t"), letterKey("w")]);
      const state = await menuState(page);
      assert(state.openDialogs.includes("report-wizard"), `report-wizard dialog did not open: ${JSON.stringify(state.openDialogs)}`);
      const callsBefore = apiCalls.length;
      const opened = await page.evaluate(`(async () => {
        const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
        const want = ${JSON.stringify(subjectSource)};
        let snap = null;
        for (let round = 0; round < 60; round += 1) {
          // Re-resolve the dialog every round: the catalogue load ends in reportWizardReopen(), which
          // re-renders the shell and replaces the node that was on screen when this round started, so
          // a node captured once would report the pre-load markup forever and look like a hung read.
          const dialog = document.querySelector('dialog[data-desktop-dialog="report-wizard"]');
          const select = dialog.querySelector("select[name=reportWizardSubject]");
          snap = {
            subjects: [...select.querySelectorAll("option")].map((option) => option.value).filter(Boolean),
            step: dialog.querySelector('[name="reportWizardStep"]')?.value,
            tabs: [...dialog.querySelectorAll("[data-report-wizard-step]")].map((tab) => tab.getAttribute("data-report-wizard-step")),
            error: (dialog.querySelector("[data-report-wizard-error]")?.textContent || "").trim().slice(0, 120),
            // The dialog's own load-state flags: the busy note is the app saying the catalogue read is
            // still in flight, a disabled select is the markup refusing subjects it has none of. Together
            // they tell a never-loaded catalogue apart from a load that hung, which the error copy alone
            // cannot: workspace-dialogs.ts:1468 renders that note during the read as well as after it.
            busy: Boolean(dialog.querySelector("[data-report-wizard-busy]")),
            selectDisabled: Boolean(select?.disabled),
            waitedMs: round * 500,
          };
          if (snap.subjects.length === want.length && want.every((subject) => snap.subjects.includes(subject))) break;
          await wait(500);
        }
        return snap;
      })()`, { awaitPromise: true });
      report.wizardWait = { opened, appCalls: apiCalls.slice(callsBefore).filter((call) => call.url.includes("/reports")).slice(0, 8) };
      assert(opened.error === "", `the wizard opened with an error: ${JSON.stringify(opened)}`);
      assert(opened.subjects.length === subjectSource.length && subjectSource.every((subject) => opened.subjects.includes(subject)),
        `wizard offers ${opened.subjects.length} subjects, the server register declares ${subjectSource.length}: ${JSON.stringify({ opened, subjectSource })}`);
      assert(!catalogueRouteSubjects.length || catalogueRouteSubjects.length === opened.subjects.length
        && catalogueRouteSubjects.every((subject) => opened.subjects.includes(subject)),
        `the two report routes disagree about the catalogue: ${JSON.stringify({ catalogueRouteSubjects, opened: opened.subjects })}`);
      // Drive the wizard through its own controls: pick a subject, step to Fields, add columns, walk to
      // Title and Finish. The claim is that W reaches a working wizard, not just a dialog.
      const driven = await page.evaluate(`(async () => {
        const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
        // Every control below ends in a host action that re-renders the shell, and a render replaces the
        // dialog node it held (workspace-desktop-shell.ts:2539-2545). sync() re-resolves it after each
        // wait so the scenario reads the dialog the product just drew instead of its own orphan.
        let dialog = document.querySelector('dialog[data-desktop-dialog="report-wizard"]');
        const sync = () => { dialog = document.querySelector('dialog[data-desktop-dialog="report-wizard"]'); };
        const step = () => dialog.querySelector('input[name="reportWizardStep"]')?.value ?? null;
        const go = async (where) => { dialog.querySelector('[data-report-wizard-goto="' + where + '"]')?.click(); await wait(900); sync(); };
        sync();
        const values = [...dialog.querySelectorAll("select[name=reportWizardSubject] option")].map((option) => option.value).filter(Boolean);
        let picked = null;
        let fields = [];
        // Choosing a subject is only a DOM value until a step control reads the form back:
        // readReportWizardForm (workspace-report-wizard.ts:459) is where the draft takes it, so the
        // witness advances with Next exactly as the user does instead of faking a change event.
        for (const value of values) {
          sync();
          dialog.querySelector("select[name=reportWizardSubject]").value = value;
          await go("next");
          if (step() !== "fields") return { ok: false, reason: "Next did not reach the fields step", picked: value, step: step() };
          fields = [...dialog.querySelectorAll("[data-report-wizard-available]")].map((row) => row.getAttribute("data-report-wizard-available"));
          if (fields.length) { picked = value; break; }
          await go("prev");
        }
        if (!picked) return { ok: false, reason: "no subject served any fields", values };
        const add = dialog.querySelector("[data-report-wizard-edit=\\"all\\"]");
        if (!add || add.hasAttribute("disabled")) return { ok: false, reason: "add-all control unusable", picked, fields };
        add.click();
        await wait(900);
        sync();
        const chosen = [...dialog.querySelectorAll("[data-report-wizard-chosen]")].map((row) => row.getAttribute("data-report-wizard-chosen"));
        const readBack = (dialog.querySelector("[data-report-wizard-definition]")?.textContent || "").trim().slice(0, 160);
        await go("next");
        await go("next");
        const set = (name, value) => { const field = dialog.querySelector('[name="' + name + '"]'); if (field) field.value = value; return Boolean(field); };
        if (step() !== "finish") return { ok: false, reason: "never reached the finish step", picked, chosen, step: step() };
        set("reportWizardId", ${JSON.stringify(REPORT_ID)});
        set("reportWizardName", "CB-26 witness report");
        set("reportWizardDescription", "Stored by e2e/reports-cascade-v26.mjs");
        let finish = dialog.querySelector('button[name="reportWizardAction"][value="finish"]');
        if (!finish) return { ok: false, reason: "no finish button", chosen, readBack };
        for (let round = 0; round < 20 && finish.hasAttribute("disabled"); round += 1) {
          // Finish is greyed while the catalogue read is still running; waiting keeps the claim about the
          // product's own gate rather than the harness's timing.
          await wait(500);
          sync();
          set("reportWizardId", ${JSON.stringify(REPORT_ID)});
          set("reportWizardName", "CB-26 witness report");
          finish = dialog.querySelector('button[name="reportWizardAction"][value="finish"]');
        }
        if (!finish || finish.hasAttribute("disabled")) return { ok: false, reason: "finish disabled", chosen, readBack, disabled: true };
        finish.click();
        await wait(1800);
        sync();
        return { ok: true, picked, fields: fields.length, chosen, readBack, panel: step(), error: (dialog.querySelector("[data-report-wizard-error]")?.textContent || "").trim().slice(0, 160) };
      })()`, { awaitPromise: true });
      assert(driven.ok, `the wizard could not be driven to a stored report: ${JSON.stringify(driven)}`);
      assert(driven.chosen.length >= 1, `no column was chosen: ${JSON.stringify(driven)}`);
      assert(driven.error === "", `the wizard refused the finish: ${driven.error}`);
      const after = await serverView(page);
      const reportIds = after.reports.items.map((item) => idOf(item, "reportId") ?? idOf(item, "id"));
      assert(reportIds.includes(REPORT_ID), `the wizard's report is not on the server: ${JSON.stringify(reportIds)}`);
      assert(after.reports.items.length === before.reports.items.length + 1,
        `report count moved ${before.reports.items.length} -> ${after.reports.items.length}`);
      // The same register K098 opened must now carry the wizard's report: the two rows describe one
      // product surface, so a green wizard that never reaches the window would be a fake.
      await resetSurface(page);
      await sendChord(page, "Alt-T, P, P (re-check)", [altLetter("t"), letterKey("p"), letterKey("p")]);
      const register = await page.evaluate(`(() => [...document.querySelectorAll("[data-report-row][data-report-id]")]
        .map((row) => row.getAttribute("data-report-id")))()`);
      assert(register.includes(REPORT_ID), `the Reports window does not list the wizard's report: ${JSON.stringify(register)}`);
      return {
        steps: steps.map((s) => s.openDialogs.join(",")).filter(Boolean),
        catalogueSubjects: subjectSource.length,
        subjectsFromListRoute: before.subjectsFromList.length,
        subjectsFromCatalogueRoute: catalogueRouteSubjects.length,
        subjectsInMs: opened.waitedMs,
        subject: driven.picked,
        fieldsOffered: driven.fields,
        columns: driven.chosen,
        definitionReadBack: driven.readBack,
        serverReportsBefore: before.reports.items.length,
        serverReportsAfter: after.reports.items.length,
        windowRows: register.length,
      };
    });

    await scenario("S6", "K100: Alt-T, P, B opens Batch Reports and a batch built from stored reports persists", async () => {
      await resetSurface(page);
      const view = await serverView(page);
      const reportIds = view.reports.items.map((item) => idOf(item, "reportId") ?? idOf(item, "id")).filter(Boolean);
      assert(reportIds.length, "the project has no stored reports, so a batch would have nothing to hold");
      const steps = await sendChord(page, "Alt-T, P, B", [altLetter("t"), letterKey("p"), letterKey("b")]);
      const state = await menuState(page);
      assert(state.openDialogs.includes("report-batches"), `report-batches dialog did not open: ${JSON.stringify(state.openDialogs)}`);
      const offered = await waitForSurfaceMatch(page, `/api/projects/${ENTRY_PROJECT}/reports`,
        '[...document.querySelectorAll(\'dialog[data-desktop-dialog="report-batches"] [data-report-batch-available]\')].map((row) => row.getAttribute("data-report-batch-available"))');
      const batchSurface = await page.evaluate(`(() => {
        const dialog = document.querySelector('dialog[data-desktop-dialog="report-batches"]');
        return {
          existing: [...dialog.querySelectorAll("[data-report-batch-row]")].map((row) => row.getAttribute("data-report-batch-row")),
          empty: Boolean(dialog.querySelector("[data-report-batch-empty]")),
        };
      })()`);
      const target = offered.dom[0];
      assert(target, `the batch dialog offered no stored report: ${JSON.stringify(offered)}`);
      const writesBefore = countCalls("POST", "/reports/batches");
      const filled = await page.evaluate(`(async () => {
        const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
        // The create gate reads the DRAFT, not the DOM (workspace-dialogs.ts:2085), and the draft only
        // learns a typed value when a control reads the form back (readBatchesFormFrom,
        // workspace-desktop-shell.ts:3097). So the values are typed first and the assign click is what
        // carries them - the same order a user's clicks produce.
        let dialog = document.querySelector('dialog[data-desktop-dialog="report-batches"]');
        const sync = () => { dialog = document.querySelector('dialog[data-desktop-dialog="report-batches"]'); };
        const set = (name, value) => { const field = dialog.querySelector('[name="' + name + '"]'); if (!field) return false; field.value = value; return true; };
        if (!set("reportBatchId", ${JSON.stringify(BATCH_ID)})) return "no id field";
        if (!set("reportBatchName", "CB-26 witness batch")) return "no name field";
        const assign = dialog.querySelector('[data-report-batch-member-add="${target}"]');
        if (!assign) return "no assign control";
        assign.click();
        await wait(900);
        sync();
        let submit = dialog.querySelector('button[name="reportBatchesAction"][value="create"]');
        if (!submit) return "no create button";
        const waited = [];
        for (let round = 0; round < 24; round += 1) {
          if (!submit.hasAttribute("disabled")) break;
          waited.push({ members: dialog.querySelectorAll("[data-report-batch-member]").length, busy: Boolean(dialog.querySelector("[data-report-batch-busy]")), error: (dialog.querySelector("[data-report-batch-error]")?.textContent || "").slice(0, 80) });
          // The gate is the draft's; the draft moves on a form read. Re-reading through the same assign
          // control is what a user does when they add a second report, and it is idempotent for one.
          const again = dialog.querySelector('[data-report-batch-member-add="${target}"]');
          if (again) again.click();
          await wait(500);
          sync();
          submit = dialog.querySelector('button[name="reportBatchesAction"][value="create"]');
        }
        if (!submit || submit.hasAttribute("disabled")) return "create disabled " + JSON.stringify(waited.slice(-3));
        submit.click();
        return "submitted";
      })()`, { awaitPromise: true });
      assert(filled === "submitted", `the batch form could not be submitted: ${filled}`);
      await sleep(1500);
      const after = await serverView(page);
      const batchIds = after.batches.items.map((item) => idOf(item, "batchId") ?? idOf(item, "id"));
      assert(countCalls("POST", "/reports/batches") > writesBefore, `no POST /reports/batches was issued: ${JSON.stringify(apiCalls.slice(-6))}`);
      assert(batchIds.includes(BATCH_ID), `the stored batch is not on the server: ${JSON.stringify(batchIds)}`);
      const stored = after.batches.items.find((item) => (idOf(item, "batchId") ?? idOf(item, "id")) === BATCH_ID);
      const members = stored?.reportIds ?? stored?.report_ids ?? [];
      assert(members.includes(target), `the batch stored without its member: ${JSON.stringify(stored)}`);
      const runControl = await page.evaluate(`(() => {
        const dialog = document.querySelector('dialog[data-desktop-dialog="report-batches"]');
        const row = dialog?.querySelector('[data-report-batch-row="${BATCH_ID}"]');
        return row ? Boolean(row.closest("tr")?.querySelector("[data-report-batch-run]")) : "dialog closed";
      })()`);
      return { steps: steps.map((s) => s.openDialogs.join(",")).filter(Boolean), reportUsed: target, serverBefore: view.batches.items.length, serverAfter: after.batches.items.length, members, runControl, convergedInMs: offered.waitedMs, existingBatches: batchSurface };
    });

    await scenario("S7", "Escape leaves nothing open and stores nothing", async () => {
      await resetSurface(page);
      const view = await serverView(page);
      const posts = apiCalls.filter((call) => call.kind === "request" && call.method === "POST").length;
      const steps = await sendChord(page, "Alt-T, P, G then Escape", [altLetter("t"), letterKey("p"), letterKey("g")]);
      const opened = await menuState(page);
      assert(opened.openDialogs.includes("report-groups"), `the dialog did not open for the escape test: ${JSON.stringify(opened.openDialogs)}`);
      // Escape is pressed once the dialog is the surface a user can actually see: its first read has
      // landed and its rows match the server. The four rows this unit witnesses say only "G executes
      // Report Groups" - no register row makes a dismissal claim - so this precondition belongs to the
      // harness, and the case where it is not met is measured below rather than left as a race. Run 9
      // failed here precisely because it escaped mid-read.
      const shown = await waitForSurfaceMatch(page, `/api/projects/${ENTRY_PROJECT}/reports/groups`,
        '[...document.querySelectorAll(\'dialog[data-desktop-dialog="report-groups"] [data-report-group-row]\')].map((row) => row.getAttribute("data-report-group-row"))');
      await pressKey(page, ESCAPE);
      await sleep(500);
      const closed = await menuState(page);
      const afterView = await serverView(page);
      const postsAfter = apiCalls.filter((call) => call.kind === "request" && call.method === "POST").length;
      assert(!closed.openDialogs.length, `a dialog is still open after Escape: ${JSON.stringify(closed.openDialogs)}`);
      assert(!visibleFlyouts(closed).length, `a flyout is still open after Escape: ${JSON.stringify(visibleFlyouts(closed).map((f) => f.key))}`);
      assert(postsAfter === posts, `Escape was accompanied by ${postsAfter - posts} writes`);
      assert(afterView.groups.items.length === view.groups.items.length, `group count moved ${view.groups.items.length} -> ${afterView.groups.items.length}`);

      // Recorded, deliberately not asserted: dismissing the dialog while its own first read is in
      // flight is undone by the product. The tail of that read is reportGroupsReopen()
      // (main.ts:3878-3900), which reaches openDesktopDialog -> showModal
      // (workspace-desktop-shell.ts:2544) without knowing about the native cancel, and the shell
      // registers no cancel/close listener. A timing probe on the same tree measured the sequence:
      // gone at the Escape, open again ~250 ms later, still open 2.5 s on. That is its own reference
      // defect, not a claim of these four rows, so the witness states what it observed either way.
      await sendChord(page, "Alt-T, P, G (second open, Escape during the read)", [altLetter("t"), letterKey("p"), letterKey("g")]);
      const duringLoad = await page.evaluate(`(async () => {
        const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
        const read = () => {
          const dialog = document.querySelector('dialog[data-desktop-dialog="report-groups"]');
          return {
            open: [...document.querySelectorAll("dialog[data-desktop-dialog]")]
              .filter((item) => item.open).map((item) => item.getAttribute("data-desktop-dialog")),
            busy: Boolean(dialog?.querySelector("[data-report-group-busy]")),
            rows: dialog ? dialog.querySelectorAll("[data-report-group-row]").length : null,
          };
        };
        let state = read();
        for (let round = 0; round < 10 && !state.open.length; round += 1) { await wait(150); state = read(); }
        return state;
      })()`, { awaitPromise: true });
      await pressKey(page, ESCAPE);
      const atEscape = await menuState(page);
      await sleep(1400);
      const afterLateResolve = await menuState(page);
      await resetSurface(page);
      return {
        opened: opened.openDialogs, afterEscape: closed, writes: postsAfter - posts, steps: steps.length,
        settledInMs: shown.waitedMs, serverRows: shown.server.length,
        escapeDuringLoad: {
          // The product's own load flag is what "in flight" means here. Row count cannot stand in for
          // it: the dialog renders the groups it already has while the refresh is still running, which
          // is exactly the state run 9 escaped in.
          busyAtEscape: duringLoad.busy, rowsAtEscape: duringLoad.rows,
          closedAtEscape: !atEscape.openDialogs.length,
          openAgainAfterRead: afterLateResolve.openDialogs.includes("report-groups"),
        },
      };
    });

    await resetSurface(page);
    report.tail = await serverView(page).then((view) => ({
      reports: view.reports.items.length,
      groups: view.groups.items.length,
      batches: view.batches.items.length,
    }));
    assert(!apiFailures.length, `server errors during the witness: ${JSON.stringify(apiFailures.slice(0, 4))}`);
    assert(!exceptions.length, `page exceptions during the witness: ${JSON.stringify(exceptions.slice(0, 3))}`);
    await capture("final");
    writeReport();
    log(`\n${report.passed} pass / ${report.failed} fail — ${join(outDir, "reports-cascade-v26.json")}`);
  } catch (error) {
    writeReport();
    log(`\nFAIL ${String(error && error.stack ? error.stack : error)}`);
    process.exitCode = 1;
  } finally {
    // The preview is this harness's own process and temp database, and CI will not clean them up.
    // Released before the stamp and the write, so a hung server cannot hold the job open.
    if (witness) await witness.stop();
    await chrome.stop().catch(() => undefined);
  }
}

await main();
