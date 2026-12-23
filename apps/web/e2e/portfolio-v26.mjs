#!/usr/bin/env node
/**
 * Version 26 File > Select Project Portfolio acceptance (CB-20) — DEBUG RUN.
 *
 * Proves in the real preview that Help's portfolio row is a filter with a server behind it, not a
 * label in a menu: the File row bound to L (ENG-KEY-K013) opens a dialog whose rows the server
 * derives from this tenant's project register, OK stores one session preference through
 * `/api/session/portfolio`, and the consequence Help states out loud happens - "the module closes
 * all open projects, then displays the projects contained in the selected portfolio in the Projects
 * window" (docs/reference/help/engineering-v26/pages.txt:2853-2862, procedure 6750-6759).
 *
 * The narrowing claim is read from the server twice: once through the shell's own project register
 * (the rows of the Projects window, with the business domain each row carries) and once through a
 * real `/api/projects` response fetched in the page. Nothing here compares the DOM to a list the
 * harness assembled by hand.
 *
 * The two hot keys are sent as real browser key events over CDP, not as synthetic KeyboardEvents,
 * because the claim is about the shell's chord router: Alt+F opens File, L runs the row.
 *
 * Usage (against an already-running preview):
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4216 node e2e/portfolio-v26.mjs
 */

import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

// HS-012: no localhost default. The witness workflow starts no preview of its own, so a default port here made a
// CI run launch Chrome, poll /preview/health against nothing and die before scenario one - the shape
// tests/test_witness_ci_boot_contract.py is written around. With an empty target `ensurePreview` boots a managed
// preview on a free port; a developer who exports CUBI_PREVIEW_URL still attaches to their own server and nothing
// is booted or stopped here.
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "portfolio-v26");
// The whole directory belongs to this run. Clearing only failure.png let frames from earlier runs
// sit beside a fresh JSON, and the copy made into docs/ would have credited those pictures to a
// run that never took them.
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });

// Which bytes the browser was served is a fact the artifact carries, not a claim a PR body makes.
// The preview serves apps/web/dist/web/src/*.bundle.js rather than the TypeScript, so after a merge
// that moves apps/web/src, a stale bundle is the one way this file could report green about code
// that no longer exists. Every built bundle is hashed on disk and again over HTTP, a mismatch aborts
// before Chrome starts, and the fingerprint goes into the JSON so a reader can reproduce it.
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

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiCalls = [];
const confirmPrompts = [];
const scenarios = [];
const screenshots = [];
// Each time a scenario had to walk the launcher to get back into the desktop shell, with the
// project ids that refused to mount on the way. Recorded separately because openDialogByMenu
// re-enters from several scenarios, and because the reference-project launcher defect shows up here.
const reentryLog = [];

const dialogSelector = 'dialog[data-desktop-dialog="select-portfolio"]';
const PORTFOLIO_PATH = "/api/session/portfolio";
// The project the witness signs in and enters the desktop shell with. Every scenario that needs a
// project open re-enters through this one first: it is the card the entry path already proved
// mounts, so the register does not have to be walked and the launcher does not have to be rebooted.
const ENTRY_PROJECT = "preview-rps-01";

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

let shotIndex = 0;
const framesMissing = [];
async function capture(page, name) {
  // Names are numbered in the order the frames were taken, so a reader can line the directory up
  // against the scenario list without matching timestamps. A frame is listed only when the file
  // exists; anything that failed to write is reported under framesMissing instead of being claimed.
  shotIndex += 1;
  const file = `portfolio-v26/${String(shotIndex).padStart(2, "0")}-${name}.png`;
  const wrote = await page
    .screenshot(file)
    .then(() => existsSync(join(artifactsDir, file)))
    .catch(() => false);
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
 * A real key event through CDP, not a synthetic KeyboardEvent: the claim is about the shell's chord
 * router, so the browser must deliver the chord. `modifiers` uses CDP's bitmask (Alt 1, Ctrl 2,
 * Meta 4, Shift 8). Both halves carry the same payload because the shell routes on `event.key`,
 * which CDP fills from `key`.
 */
async function pressKey(page, event) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", ...event });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...event });
  await sleep(160);
}

const KEY = {
  altF: { key: "f", code: "KeyF", windowsVirtualKeyCode: 70, nativeVirtualKeyCode: 70, modifiers: 1 },
  l: { key: "l", code: "KeyL", windowsVirtualKeyCode: 76, nativeVirtualKeyCode: 76 },
};

/** Focus something inside the shell host so a document-level chord has a target. */
async function focusShell(page) {
  const focused = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="workspace"]');
    if (!trigger) return "no menubar trigger";
    trigger.focus();
    return document.activeElement === trigger ? "menubar trigger" : "focus refused";
  })()`);
  assert(focused === "menubar trigger", `could not focus the shell for the chord: ${focused}`);
}

async function openFileMenu(page) {
  // The shell opens the focused menubar trigger (focus-follows-arrow at
  // workspace-desktop-shell.ts), so the File menu may already be expanded when a
  // scenario begins; a bare trigger.click() would TOGGLE an already-open menu
  // closed. Drive it to "open" idempotently. Opening through the real click
  // handler still proves the row the shell renders when File is opened.
  const res = await page.evaluate(`(() => {
    const findTrigger = () => [...document.querySelectorAll('[data-desktop-menu="workspace"]')]
      .find((e) => e.getClientRects().length > 0);
    const isOpen = () => {
      const popup = document.querySelector('[data-desktop-popup="workspace"]');
      return Boolean(popup && !popup.hidden && popup.getClientRects().length > 0);
    };
    const trigger = findTrigger();
    if (!trigger) return { ok: false, why: "no File trigger" };
    if (trigger.getAttribute("aria-expanded") === "true") trigger.click();
    if (!isOpen()) trigger.click();
    const popup = document.querySelector('[data-desktop-popup="workspace"]');
    return { ok: isOpen(), expanded: trigger.getAttribute("aria-expanded"),
      hidden: popup ? popup.hidden : "no-popup", rects: popup ? popup.getClientRects().length : "n/a" };
  })()`);
  assert(res.ok, `File menu did not open: ${JSON.stringify(res)}`);
  await sleep(200);
}

async function fileRowModel(page) {
  return page.evaluate(`(() => {
    const row = document.querySelector('[data-desktop-item="file.select-portfolio"]');
    if (!row) return null;
    return {
      id: row.getAttribute("data-desktop-item"),
      access: row.getAttribute("data-desktop-item-access") ?? "",
      command: row.getAttribute("data-desktop-command") ?? "",
      shortcut: (row.querySelector(".cp-menubar-item-shortcut")?.textContent ?? "").trim(),
      label: (row.textContent || "").trim().replace(/\\s+/g, " "),
      visible: row.getClientRects().length > 0,
      disabled: row.hasAttribute("disabled"),
    };
  })()`);
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    if (!dialog || !dialog.open) return { open: false };
    const text = (selector) => dialog.querySelector(selector)?.textContent?.trim() ?? "";
    const rows = [...dialog.querySelectorAll("[data-portfolio-row]")].map((label) => {
      const input = label.querySelector("input[name=\\"portfolioKey\\"]");
      return {
        key: label.getAttribute("data-portfolio-row"),
        value: input?.value ?? "",
        checked: Boolean(input?.checked),
        disabled: Boolean(input?.disabled),
        count: Number(label.querySelector("[data-portfolio-count]")?.getAttribute("data-portfolio-count") ?? -1),
        label: (label.textContent || "").trim().replace(/\\s+/g, " "),
      };
    });
    return {
      open: true,
      title: text("h2"),
      rows,
      current: dialog.querySelector("[data-portfolio-current]")?.getAttribute("data-portfolio-current") ?? "",
      sourceNote: text("[data-portfolio-source]"),
      effectNote: text("[data-portfolio-effect]"),
      busy: Boolean(dialog.querySelector("[data-portfolio-busy]")),
      error: text("[data-portfolio-error]"),
      empty: Boolean(dialog.querySelector("[data-portfolio-empty]")),
      unstored: Boolean(dialog.querySelector("[data-portfolio-unstored]")),
      okDisabled: Boolean(dialog.querySelector('[name="portfolioAction"][value="select"]')?.disabled),
      reloadDisabled: Boolean(dialog.querySelector('[name="portfolioAction"][value="reload"]')?.disabled),
    };
  })()`);
}

/** Wait until the session read has landed: rows are rendered and the dialog is not busy. */
async function waitSettled(page, timeoutMs = 25000) {
  for (let waited = 0; waited < timeoutMs; waited += 250) {
    const state = await dialogState(page);
    if (state.open && !state.busy && (state.rows.length > 0 || state.error || state.empty)) return state;
    await sleep(250);
  }
  const last = await dialogState(page);
  assert(last.open, "the Select Project Portfolio dialog never opened");
  assert(!last.busy, "the dialog stayed busy: the session read never finished");
  return last;
}

/** After a successful select the app closes the dialog and narrows the session, so
 *  the settled choice is read over HTTP rather than from a dialog that is gone. */
async function waitStored(page, key, timeoutMs = 20000) {
  let fresh = null;
  for (let waited = 0; waited < timeoutMs; waited += 250) {
    fresh = await serverView(page);
    if (fresh.portfolio?.current === key) return fresh;
    await sleep(250);
  }
  return fresh;
}

async function submit(page, action) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(dialogSelector)} + ' [name="portfolioAction"][value="${action}"]');
    if (!button) return "missing";
    if (button.disabled) return "disabled";
    button.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `submit ${action}: ${clicked}`);
}

async function chooseRow(page, key) {
  const result = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(dialogSelector)} + ' input[name="portfolioKey"][value="' + ${JSON.stringify(key)} + '"]');
    if (!input) return "missing";
    if (input.disabled) return "disabled";
    input.click();
    return input.checked ? "checked" : "click did not check it";
  })()`);
  assert(result === "checked", `choosing ${key}: ${result}`);
  await sleep(200);
}

async function closeDialog(page) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (!(await dialogState(page)).open) {
      await sleep(300);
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

/**
 * Open the dialog the way a user does - File menu, then the row - after settling any dialog an
 * earlier scenario left on screen. A modal dialog owns the keyboard, so the File trigger cannot be
 * clicked while one is open.
 */
async function openDialogByMenu(page) {
  const leftover = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    return Boolean(dialog && dialog.open);
  })()`);
  if (leftover) {
    const closed = await closeDialog(page);
    assert(closed, "the dialog left open by the previous scenario would not close");
  }
  // A portfolio switch closes every open project, which unmounts the desktop shell to the
  // launcher (main.ts renderBootstrapState). Help's File menu exists only inside the shell, so
  // re-enter it before driving the menu; this is the state the previous scenario legitimately left.
  const mounted = await page.evaluate(`(() => [...document.querySelectorAll('[data-desktop-menu="workspace"]')]
    .some((element) => element.getClientRects().length > 0))()`);
  if (!mounted) {
    const reentry = await openFirstProject(page, ENTRY_PROJECT);
    reentryLog.push({ id: reentry.id, unopenable: reentry.unopenable });
  }
  await openFileMenu(page);
  const model = await fileRowModel(page);
  assert(model, "the File menu has no Select Project Portfolio row");
  assert(!model.disabled, "the Select Project Portfolio row is disabled");
  const clicked = await page.evaluate(`(() => {
    const row = document.querySelector('[data-desktop-item="file.select-portfolio"]');
    if (!row) return "missing";
    row.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `File row click: ${clicked}`);
  await page.waitForSelector(`${dialogSelector}[open]`, "select-portfolio dialog raised from the File menu", 15000);
  return waitSettled(page);
}

/** The same surface raised by Help's chord: Alt+F opens File, L runs the row. */
async function openDialogByChord(page) {
  const leftover = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    return Boolean(dialog && dialog.open);
  })()`);
  if (leftover) {
    const closed = await closeDialog(page);
    assert(closed, "the dialog left open by the previous scenario would not close");
  }
  await focusShell(page);
  await pressKey(page, KEY.altF);
  const menuUp = await page.evaluate(`(() => {
    const popup = document.querySelector('[data-desktop-popup="workspace"]');
    return Boolean(popup) && popup.getClientRects().length > 0;
  })()`);
  assert(menuUp, "Alt+F did not open the File menu");
  await pressKey(page, KEY.l);
  await page.waitForSelector(`${dialogSelector}[open]`, "select-portfolio dialog raised by Alt-F, L", 15000);
  return waitSettled(page);
}

/** What the session itself sees, read over HTTP from inside the page (same cookie, same routes). */
async function serverView(page) {
  return page.evaluate(`(async () => {
    const portfolio = await fetch(${JSON.stringify(PORTFOLIO_PATH)}, { credentials: "same-origin" }).then((response) => response.json());
    const projects = await fetch("/api/projects", { credentials: "same-origin" }).then((response) => response.json());
    const rows = (projects.projects ?? []).map((project) => ({
      id: project.project_id,
      domain: project.business_domain ?? "",
    }));
    return { portfolio, rows };
  })()`, { awaitPromise: true });
}

/**
 * The project register as the product renders it, with the domain each row is filed under.
 *
 * Two surfaces can hold it, and which one is on screen depends on the scenario: the Projects
 * window inside the desktop shell (`[data-project-row]`, carrying its own data-project-domain),
 * or the launcher the shell falls back to once every project tab is closed - Help's "opening a
 * portfolio closes the projects this browser has open" lands exactly there, because
 * project.close-all leaves no active project and main.ts re-renders renderBootstrapState. The
 * launcher cards are `.cp-project-option[data-project-id]` and carry no domain, so they are
 * filed under their domain from the server register rather than assumed.
 */
async function registerRows(page, timeoutMs = 20000) {
  const shellRows = async () => page.evaluate(`(() => [...document.querySelectorAll("[data-project-row]")].map((row) => ({
    id: row.getAttribute("data-project-row"),
    domain: row.getAttribute("data-project-domain") ?? "",
  })))()`);
  for (let waited = 0; waited <= timeoutMs; waited += 250) {
    if ((await shellRows()).length) return shellRows();
    const launcher = await page.evaluate(`(() => [...document.querySelectorAll(".cp-project-option[data-project-id]")].map((b) => b.getAttribute("data-project-id")))()`);
    if (launcher.length) {
      const view = await serverView(page);
      const domainById = new Map(view.rows.map((row) => [row.id, row.domain]));
      return launcher.map((id) => ({ id, domain: domainById.get(id) ?? "not-in-server-register" }));
    }
    await sleep(250);
  }
  const seen = await page.evaluate(`(() => ({
    register: Boolean(document.querySelector("[data-project-register]")),
    cards: document.querySelectorAll(".cp-project-option[data-project-id]").length,
    dialogs: [...document.querySelectorAll("dialog")].filter((d) => d.open).length,
    body: (document.body.innerText || "").replace(/\\s+/g, " ").slice(0, 120),
  }))()`);
  assert(false, `no project register on either surface after ${Math.round(timeoutMs / 1000)}s: ${JSON.stringify(seen)}`);
}

/**
 * Open the first project that actually reaches the desktop shell, and report the ones that did not.
 *
 * The launcher offers the whole register, and a shared-reference project (CUBI-REF-*) does not
 * mount: main.ts:7083 disables every card, awaits bootstrap.selectProject, and the POST /open
 * answers 200 while no shell, tab or grid is ever rendered and the cards stay disabled (measured
 * 2026-12-10: 12s on the launcher, url still /app?view=live). That is a launcher defect outside
 * this unit, so the witness records the unopenable ids as evidence and continues with a project
 * that does open, instead of asserting a Help behaviour on a surface that cannot show it.
 */
async function openFirstProject(page, preferred) {
  const tried = [];
  for (let round = 0; round < 4; round += 1) {
    // Reloading the launcher reboots the whole workspace app, and that boot is slow enough on this
    // host to outlast the app's own startup timer (measured 2026-12-10 twice: /app?view=live served
    // at 20:44:55 and 20:52:16, the page's first GET /api/session answered 31-33s later, with zero
    // console errors, zero exceptions and zero 5xx). So the reload is a last resort: the projects
    // are tried in register order with the project this witness already opened on entry first,
    // because that one is known to mount and needs no reboot at all.
    const rows = await registerRows(page, round ? 75000 : 20000);
    const order = preferred && rows.some((row) => row.id === preferred)
      ? [preferred, ...rows.map((row) => row.id).filter((id) => id !== preferred)]
      : rows.map((row) => row.id);
    const candidateId = order.find((id) => !tried.includes(id));
    if (!candidateId) break;
    await openProjectFromRegister(page, candidateId, { soft: true });
    let mounted = false;
    for (let waited = 0; waited <= 12000 && !mounted; waited += 250) {
      mounted = await page.evaluate(`(() => Boolean(document.querySelector('[data-project-tab="${candidateId}"]')))()`);
      if (!mounted) await sleep(250);
    }
    if (mounted) {
      // Same settle the entry path gives the freshly mounted shell before it is driven.
      await sleep(1200);
      return { id: candidateId, unopenable: tried };
    }
    tried.push(candidateId);
    await page.navigate(`${baseUrl}/app?view=live`, null, "launcher after an unopenable project");
  }
  assert(false, `no project in the register opened into a desktop tab; unopenable: ${JSON.stringify(tried)}`);
}

async function tabIds(page) {
  return page.evaluate(`(() => [...document.querySelectorAll(".cp-project-tabs [data-project-tab]")].map((tab) => tab.getAttribute("data-project-tab")))()`);
}

async function openProjectFromRegister(page, projectId, options = {}) {
  const soft = Boolean(options.soft);
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('[data-project-row="${projectId}"] [data-project-open]')
      || document.querySelector('[data-project-select="${projectId}"]')
      || document.querySelector('.cp-project-option[data-project-id="${projectId}"]');
    if (!button) return "missing";
    if (button.hasAttribute("disabled")) return "disabled";
    button.click();
    return "clicked";
  })()`);
  if (soft) return clicked;
  assert(clicked === "clicked", `opening ${projectId}: ${clicked}`);
  await page.waitFor(
    `document.querySelector('[data-project-tab="${projectId}"]') !== null`,
    `project tab for ${projectId}`,
    25000,
  );
  await sleep(800);
  return clicked;
}

async function main() {
  // The boot comes first: a browser against a port nobody is listening on is the failure these files carried in
  // CI, and the health check below is the first request that needs the runtime.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  await verifyServedBundles();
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
    if (url.includes(PORTFOLIO_PATH) || url.includes("/api/projects")) {
      apiCalls.push({ kind: "request", method: params.request.method, url: url.replace(baseUrl, ""), at: Date.now() });
    }
    if (url.includes("/api/") && params.response?.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes(PORTFOLIO_PATH) || url.includes("/api/projects")) {
      apiCalls.push({ kind: "response", status: params.response.status, url: url.replace(baseUrl, "") });
    }
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  // Applying a portfolio runs `project.close-all`, and that command confirms when a project still
  // holds unsaved edits. An unhandled modal blocks the CDP calls that follow it, so the dialog is
  // answered here and recorded - S4 has to be able to say whether the browser actually asked.
  page.cdp.on("Page.javascriptDialogOpening", (params) => {
    confirmPrompts.push({ at: new Date().toISOString(), type: params.type, message: String(params.message ?? "").slice(0, 240) });
    page.cdp.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => undefined);
  });

  const report = {
    contract: "cubi-portfolio-selection.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    bundle: { fingerprint: bundleFingerprint, files: bundleFiles, served: servedBundles },
    scenarios,
    screenshots,
    framesMissing,
    exceptions,
    consoleErrors,
    apiFailures,
    apiCalls,
    confirmPrompts,
    reentryLog,
  };

  function writeReport() {
    report.scenarios = scenarios;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    writeFileSync(join(outDir, "portfolio-v26.json"), JSON.stringify(report, null, 2));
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
    await setLanguage(page, "en");

    // The starting point of every claim below: what the session can read before any choice is made.
    const baseline = await serverView(page);
    assert(baseline.portfolio?.contract_version === "cubi-portfolio-selection.v1",
      `the portfolio route did not answer its contract: ${JSON.stringify(baseline.portfolio).slice(0, 160)}`);
    report.baseline = {
      portfolios: baseline.portfolio.portfolios,
      current: baseline.portfolio.current,
      persisted: baseline.portfolio.persisted,
      totalProjectCount: baseline.portfolio.total_project_count,
      readableProjects: baseline.rows.length,
    };
    assert(baseline.portfolio.persisted === true,
      "this deployment cannot store the portfolio choice, so OK would only ever refuse");

    await scenario("S1", "File carries Select Project Portfolio on L and the row opens the session dialog", async () => {
      await openFileMenu(page);
      const model = await fileRowModel(page);
      assert(model, "the File menu has no Select Project Portfolio row");
      assert(model.access === "l", `row access key is ${JSON.stringify(model.access)}, Help says l`);
      assert(model.command === "dialog.select-portfolio", `row command is ${JSON.stringify(model.command)}`);
      assert(/Alt\+F, ?L/i.test(model.shortcut), `row shortcut is ${JSON.stringify(model.shortcut)}`);
      assert(model.visible, "the File row is not rendered");
      assert(/Select Project Portfolio/.test(model.label), `row label is ${JSON.stringify(model.label)}`);
      const state = await openDialogByMenu(page);
      // The File row is Help's command name; the surface it raises is Help's dialog name,
      // "Select a Portfolio" (pages.txt:4081, 35522).
      assert(state.title === "Select a Portfolio", `dialog title is ${JSON.stringify(state.title)}`);
      assert(state.rows.length > 0, "the dialog has no portfolio rows and did not report why");
      assert(state.rows.some((row) => row.key === "all"), "the dialog is missing Help's unfiltered row");
      assert(state.rows.filter((row) => row.checked).length === 1, `radios: ${JSON.stringify(state.rows)}`);
      assert(/Help pages\.txt:2853-2862/.test(state.effectNote), `effect note: ${JSON.stringify(state.effectNote)}`);
      await capture(page, "s1-dialog");
      await closeDialog(page);
      return { model, rows: state.rows, current: state.current };
    });

    await scenario("S2", "Every row is the server's, derived from the project register", async () => {
      const state = await openDialogByMenu(page);
      const fresh = await serverView(page);
      const serverRows = fresh.portfolio.portfolios.map((option) => ({ key: option.key, label: option.label, count: option.project_count }));
      const domRows = state.rows.map((row) => ({ key: row.key, label: row.label.replace(/\s*\(\d+\)\s*$/, "").trim(), count: row.count }));
      assert(domRows.length === serverRows.length, `the page shows ${domRows.length} rows, the server returned ${serverRows.length}`);
      for (const server of serverRows) {
        const drawn = domRows.find((row) => row.key === server.key);
        assert(drawn, `row ${server.key} is missing from the dialog`);
        assert(drawn.count === server.count, `row ${server.key} claims ${drawn.count}, the register holds ${server.count}`);
      }
      // The rows describe this tenant's projects, not a list the page invented: each domain count
      // has to equal what the readable project register actually files under that domain.
      const domainTally = new Map();
      for (const row of fresh.rows) domainTally.set(row.domain, (domainTally.get(row.domain) ?? 0) + 1);
      for (const server of serverRows) {
        if (server.key === "all") {
          assert(server.count === fresh.rows.length, `the All row claims ${server.count} of ${fresh.rows.length} readable projects`);
          continue;
        }
        assert(domainTally.get(server.key) === server.count, `row ${server.key} claims ${server.count}, register tally is ${domainTally.get(server.key)}`);
      }
      assert(/Business Domain/i.test(state.sourceNote), `source note: ${JSON.stringify(state.sourceNote)}`);
      await capture(page, "s2-rows");
      await closeDialog(page);
      return { serverRows, domRows, readableProjects: fresh.rows.length, current: fresh.portfolio.current };
    });

    await scenario("S3", "Alt-F, L opens the dialog as a real key cascade and reads the session (ENG-KEY-K013)", async () => {
      const readsBefore = countCalls("GET", PORTFOLIO_PATH);
      const state = await openDialogByChord(page);
      const readsAfter = countCalls("GET", PORTFOLIO_PATH);
      assert(state.open, "the chord did not raise the dialog");
      assert(state.title === "Select a Portfolio", `the chord raised another surface: ${JSON.stringify(state.title)}`);
      assert(readsAfter > readsBefore, `the chord never reached the session read (${readsBefore} -> ${readsAfter})`);
      await capture(page, "s3-alt-f-l");
      await closeDialog(page);
      return { reads: [readsBefore, readsAfter], rows: state.rows.length };
    });

    await scenario("S4", "OK stores the choice and only that portfolio's projects stay available", async () => {
      // Narrowing to the entry project's own business domain is still a real portfolio switch - the
      // claim is that rows of other domains disappear - and it keeps this witness on a register that
      // still contains the project every later scenario enters the shell with. A portfolio without it
      // would leave S5/S6 with no openable card and force a launcher reboot.
      const entryDomain = baseline.rows.find((row) => row.id === ENTRY_PROJECT)?.domain;
      const candidates = baseline.portfolio.portfolios.filter((option) => option.key !== "all" && option.project_count > 0);
      const target = candidates.find((option) => option.key === entryDomain) ?? candidates[0];
      assert(target, `no single-domain portfolio to select: ${JSON.stringify(baseline.portfolio.portfolios)}`);
      await openDialogByMenu(page);
      await chooseRow(page, target.key);
      const writesBefore = countCalls("PUT", PORTFOLIO_PATH) + countCalls("POST", PORTFOLIO_PATH);
      await submit(page, "select");
      // The app persists the choice and closes the dialog, so the stored session is
      // proven over HTTP (not by re-reading a dialog that is gone).
      let state = await waitStored(page, target.key);
      const writesAfter = countCalls("PUT", PORTFOLIO_PATH) + countCalls("POST", PORTFOLIO_PATH);
      assert(writesAfter > writesBefore, `OK issued no write to the session route (${writesBefore} -> ${writesAfter})`);
      assert(state.portfolio?.current === target.key, `the stored session still reports ${JSON.stringify(state.portfolio?.current)}, not ${target.key}`);
      // The stored session answers as soon as the PUT lands, but the success path then
      // re-reads the register and only closes the open projects after that (main.ts
      // applyPortfolioSelection: refreshProjects, then project.close-all), so the dialog
      // goes away a beat later. Wait for the re-render instead of sampling it mid-flight.
      let closed = await dialogState(page);
      for (let waited = 0; waited < 12000 && closed.open; waited += 250) {
        await sleep(250);
        closed = await dialogState(page);
      }
      assert(!closed.open, "the dialog was still open 12s after a stored selection");
      const rows = await registerRows(page);
      const foreign = rows.filter((row) => row.domain !== target.key);
      assert(foreign.length === 0, `the Projects window still lists other portfolios' projects: ${JSON.stringify(foreign.slice(0, 4))}`);
      assert(rows.length === target.project_count, `the window lists ${rows.length} projects, the register holds ${target.project_count} in ${target.key}`);
      const fresh = await serverView(page);
      assert(fresh.portfolio.current === target.key, `the server session says ${JSON.stringify(fresh.portfolio.current)}`);
      assert(fresh.rows.length === target.project_count, `/api/projects returned ${fresh.rows.length} under ${target.key}`);
      assert(fresh.rows.every((row) => row.domain === target.key), "the server answer mixed domains");
      await capture(page, "s4-narrowed");
      return {
        portfolio: { key: target.key, label: target.label, projectCount: target.project_count },
        chosenFrom: entryDomain === target.key ? "entry-project domain" : "first portfolio with projects",
        writes: [writesBefore, writesAfter],
        registerRows: rows.length,
        serverRows: fresh.rows.length,
        confirmPrompts: confirmPrompts.length,
      };
    });

    await scenario("S5", "Opening a portfolio closes the projects this browser has open", async () => {
      const first = await openFirstProject(page, ENTRY_PROJECT);
      const beforeTabs = await tabIds(page);
      assert(beforeTabs.includes(first.id), `the project did not open a tab: ${JSON.stringify(beforeTabs)}`);
      await openDialogByMenu(page);
      const allRow = (await dialogState(page)).rows.find((row) => row.key === "all");
      assert(allRow, "the dialog lost Help's unfiltered row");
      await chooseRow(page, "all");
      const writesBefore = countCalls("PUT", PORTFOLIO_PATH) + countCalls("POST", PORTFOLIO_PATH);
      await submit(page, "select");
      const state = await waitStored(page, "all");
      const writesAfter = countCalls("PUT", PORTFOLIO_PATH) + countCalls("POST", PORTFOLIO_PATH);
      assert(writesAfter > writesBefore, `OK issued no write (${writesBefore} -> ${writesAfter})`);
      assert(state.portfolio?.current === "all", `the stored session still reports ${JSON.stringify(state.portfolio?.current)}`);
      await page.waitFor(`document.querySelectorAll(".cp-project-tabs [data-project-tab]").length === 0`, "open projects closed", 20000);
      const afterTabs = await tabIds(page);
      assert(afterTabs.length === 0, `the portfolio switch left tabs open: ${JSON.stringify(afterTabs)}`);
      await closeDialog(page);
      const rows = await registerRows(page);
      const fresh = await serverView(page);
      assert(rows.length === baseline.portfolio.total_project_count || fresh.rows.length === baseline.portfolio.total_project_count,
        `All did not restore the register (${rows.length} rows, ${fresh.rows.length} readable, ${baseline.portfolio.total_project_count} total)`);
      await capture(page, "s5-closed-and-widened");
      return {
        closedProject: first.id,
        unopenableProjects: first.unopenable,
        tabs: [beforeTabs.length, afterTabs.length],
        writes: [writesBefore, writesAfter],
        registerRows: rows.length,
        serverRows: fresh.rows.length,
        confirmPrompts: confirmPrompts.length,
      };
    });

    await scenario("S6", "Cancel writes nothing and leaves the session's portfolio alone", async () => {
      await openDialogByMenu(page);
      const before = await dialogState(page);
      const other = before.rows.find((row) => !row.checked);
      assert(other, "the dialog has only one row to move to");
      await chooseRow(page, other.key);
      const writesBefore = countCalls("PUT", PORTFOLIO_PATH) + countCalls("POST", PORTFOLIO_PATH);
      const cancelled = await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(dialogSelector)} + " [data-dialog-cancel]");
        if (!button) return "missing";
        button.click();
        return "clicked";
      })()`);
      assert(cancelled === "clicked", `Cancel: ${cancelled}`);
      for (let attempt = 0; attempt < 40 && (await dialogState(page)).open; attempt += 1) await sleep(150);
      assert(!(await dialogState(page)).open, "Cancel did not close the dialog");
      const writesAfter = countCalls("PUT", PORTFOLIO_PATH) + countCalls("POST", PORTFOLIO_PATH);
      assert(writesAfter === writesBefore, `Cancel wrote to the session route (${writesBefore} -> ${writesAfter})`);
      const fresh = await serverView(page);
      assert(fresh.portfolio.current === before.current, `Cancel changed the session portfolio to ${JSON.stringify(fresh.portfolio.current)}`);
      await capture(page, "s6-cancel");
      return { movedTo: other.key, current: fresh.portfolio.current, writes: [writesBefore, writesAfter] };
    });

    await scenario("S7", "Reload re-reads the session and keeps the draft the user was on", async () => {
      await openDialogByMenu(page);
      const before = await dialogState(page);
      const draft = before.rows.find((row) => !row.checked);
      assert(draft, "the dialog has only one row to move to");
      await chooseRow(page, draft.key);
      const readsBefore = countCalls("GET", PORTFOLIO_PATH);
      await submit(page, "reload");
      for (let waited = 0; waited < 25000; waited += 250) {
        if (countCalls("GET", PORTFOLIO_PATH) > readsBefore) {
          const state = await dialogState(page);
          if (state.open && !state.busy) break;
        }
        await sleep(250);
      }
      const state = await dialogState(page);
      assert(state.open, "the dialog closed on Reload");
      assert(countCalls("GET", PORTFOLIO_PATH) > readsBefore, `Reload issued no session read (${readsBefore})`);
      assert(state.rows.find((row) => row.checked)?.key === draft.key, `Reload dropped the draft (now ${JSON.stringify(state.rows)})`);
      assert(state.current === before.current, `Reload changed the stored portfolio (${before.current} -> ${state.current})`);
      const writes = countCalls("PUT", PORTFOLIO_PATH) + countCalls("POST", PORTFOLIO_PATH);
      await capture(page, "s7-reload");
      return { reads: [readsBefore, countCalls("GET", PORTFOLIO_PATH)], draft: draft.key, current: state.current, writes };
    });

    await scenario("S8", "OK on the portfolio that is already current writes nothing and closes nothing", async () => {
      // S6 and S7 leave the shell mounted with the entry project still open, so S8 does not
      // re-open anything unless the surface genuinely lost it - re-opening costs a launcher boot.
      const openTabs = await tabIds(page);
      const first = openTabs.includes(ENTRY_PROJECT)
        ? { id: ENTRY_PROJECT, unopenable: reentryLog.at(-1)?.unopenable ?? [] }
        : await openFirstProject(page, ENTRY_PROJECT);
      const tabsBefore = await tabIds(page);
      assert(tabsBefore.includes(first.id), `the project did not open a tab: ${JSON.stringify(tabsBefore)}`);
      await openDialogByMenu(page);
      const state = await dialogState(page);
      const currentRow = state.rows.find((row) => row.checked);
      assert(currentRow && currentRow.key === state.current, `the dialog did not open on the stored portfolio: ${JSON.stringify(state.rows)}`);
      const writesBefore = countCalls("PUT", PORTFOLIO_PATH) + countCalls("POST", PORTFOLIO_PATH);
      await submit(page, "select");
      for (let waited = 0; waited < 6000; waited += 250) {
        const busy = await dialogState(page);
        if (!busy.busy && busy.current === state.current) break;
        await sleep(250);
      }
      const after = await dialogState(page);
      const writesAfter = countCalls("PUT", PORTFOLIO_PATH) + countCalls("POST", PORTFOLIO_PATH);
      assert(after.open, "OK on the unchanged portfolio closed the dialog");
      assert(!after.error, `the unchanged OK reported ${after.error}`);
      assert(writesAfter === writesBefore, `an unchanged OK wrote to the session route (${writesBefore} -> ${writesAfter})`);
      const tabsAfter = await tabIds(page);
      assert(tabsAfter.includes(first.id), `an unchanged OK closed the open project: ${JSON.stringify(tabsAfter)}`);
      await capture(page, "s8-unchanged");
      await closeDialog(page);
      return { current: after.current, writes: [writesBefore, writesAfter], tabs: [tabsBefore.length, tabsAfter.length], unopenableProjects: first.unopenable };
    });
  } catch (error) {
    try {
      await capture(page, "failure");
    } catch { /* the page may already be gone */ }
    const fatal = String(error && error.stack ? error.stack : error);
    report.fatal = fatal;
    // A fatal that escapes outside a recorded leg has to reach the list the stamp scores, or the artifact of a run
    // that never finished reads `status: passed` - the shape HS-007 booked for `edit-replace-v26`. Only when no
    // recorded leg already failed, so an ordinary red run keeps its own scenario count.
    if (!scenarios.some((entry) => entry.status === "fail")) {
      record("fatal", "the walk threw outside its recorded legs", "fail", { error: fatal });
    }
    throw error;
  } finally {
    // Released before anything is serialised, and after the last call that needs the preview: a write that threw
    // between these two lines would leave the runner holding the port it booted, which is the ordering
    // apps/web/e2e/witness-boot.test.mjs refuses a seventh of.
    if (witness?.stop) await witness.stop();
    stampWitnessReport(report, scenarios);
    writeReport();
    await chrome.stop().catch(() => {});
  }

  log(`\nArtifacts: ${outDir}`);
  if (exceptions.length || consoleErrors.length || apiFailures.length) {
    log(`EXCEPTIONS=${exceptions.length} CONSOLE_ERRORS=${consoleErrors.length} API_FAILURES=${apiFailures.length}`);
    for (const item of apiFailures) log(`  api failure ${item.status} ${item.url}`);
  }
}

main().catch(async (error) => {
  log(String(error && error.stack ? error.stack : error));
  // The teardown inside main releases what it booted. This covers the paths that never reach it - a boot whose
  // health check throws, or a Chrome that will not start - so a failed run cannot leave the runner holding the
  // port. On the walked path the runtime is already stopped and a second stop is a no-op.
  if (witness?.stop) await witness.stop().catch(() => {});
  process.exitCode = 1;
});




