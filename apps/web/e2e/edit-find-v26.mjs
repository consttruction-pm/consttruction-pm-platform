#!/usr/bin/env node
/**
 * UTIL-002d — Edit > Find / Find Next over the active window, witnessed in the running preview.
 *
 * Help v26 states the rule twice and identically. On the Find Toolbar (printed p.30): "Find — Opens the
 * Find dialog box. In this dialog box, you can search for a value you specify in the active window",
 * with the row's window column `All` (pages.txt:3011-3015), and "Find Next — Finds the next occurrence
 * of the search criteria you previously entered in the Find dialog box" (pages.txt:3026-3029). In
 * Using Hot Keys (printed p.63) the same two sentences are bound to Ctrl+F / Edit > Find and
 * F3 / Edit > Find Next (pages.txt:5056-5060, 5070-5073), and the Edit-menu table (printed p.14) gives
 * the chords Alt-E, F and Alt-E, N (pages.txt:2089-2090). The corpus never says "global search"
 * (`grep -c "global search"` over pages.txt is 0), so the surface must search the window the user
 * stands in — which is what these scenarios measure rather than assert in a unit test.
 *
 * The harness proves, against the served bundle: that the command reaches from the menu, the rail and
 * the shortcut catalogue; that Ctrl+F opens a dialog named for the active window while that window is
 * a register, leaving the activity quick-search alone; that a Find in the activity table reaches a row
 * the table has not painted (a collapsed WBS branch) and the reveal expands it and lands the selection
 * on it; that Find Next keeps walking and wrapping after the dialog is closed; that Match case changes
 * the result set; that a blank value and a missing value are refused without any write; that a register
 * window searches its own rendered rows and names the cell that matched; that the WBS window searches
 * code and name and selects the node; and that the Persian dialog is right-to-left with no English
 * string left in it.
 *
 * Find is read-only: every /api/ POST the page makes is recorded and the scenarios assert the count
 * they caused is zero, so the shared preview database cannot move.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/edit-find-v26.mjs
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
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-11";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const PROJECT = "preview-rps-01";
const DIALOG = "dialog[data-find-dialog]";
const COMMAND = '[data-desktop-command="edit.find"]';
// The register windows and the menu row that opens each, verified against workspace-desktop-shell.ts
// and used by the DOM probe of 2026-12-11 (probe-find-dom.mjs) that fixed these markers in the code.
const WINDOWS = {
  schedule: null,
  wbs: ["project", "project.wbs"],
  calendars: ["organization", "org.calendars"],
  resources: ["organization", "org.resources"],
  roles: ["organization", "org.roles"],
  risks: ["project", "project.risks-window"],
  issues: ["project", "project.issues-window"],
  documents: ["project", "project.documents-window"],
  expenses: ["project", "project.expenses-window"],
  thresholds: ["project", "project.thresholds"],
  assignments: ["project", "project.assignments-window"],
  reports: ["tools", "tools.reports.window"],
};
const outDir = join(artifactsDir, "edit-find-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `edit-find-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const writes = [];
let initialLocale = "";
// The bytes the page actually loaded, hashed inside the browser from the URL its script tag used. A run
// that cannot name them cannot claim it witnessed this build.
let servedBundle = null;
// Set to a real reset once the page exists; a scenario that fails must not leave an open dialog or a
// collapsed tree for the next one to trip over.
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
    // The walk continues after a failure so one run reports everything that is broken, the way the
    // other v26 harnesses do; main() still exits 1 because a red scenario is a red witness. The page is
    // put back to a known state first, so a failure here cannot be excused by the mess it left behind.
    await recoverPage();
  }
}

async function capture(page, name) {
  const file = `edit-find-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function key(page, keyName, code, keyCode, modifiers = 0) {
  const base = { key: keyName, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers };
  await page.cdp.send("Input.dispatchKeyEvent", { type: modifiers ? "rawKeyDown" : "keyDown", ...base });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
  await sleep(300);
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
  await sleep(700);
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
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(900);
}

/** The window the shell considers active, straight from the workspace root's dataset. */
function activeMenu() {
  return `(() => document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null)()`;
}

/** Opens a window through its rail tab or its menu row, the way a user would. */
async function openWindow(page, key) {
  const via = WINDOWS[key];
  const hasTab = await page.evaluate(`Boolean(document.querySelector('[data-window-open="${key}"]'))`);
  if (hasTab) {
    await page.click(`[data-window-open="${key}"]`);
  } else {
    assert(via, `${key} has no known menu route`);
    const [menuId, itemId] = via;
    const triggered = await page.evaluate(`(() => {
      const trigger = document.querySelector('[data-desktop-menu="${menuId}"]');
      if (!trigger) return false;
      trigger.click();
      return true;
    })()`);
    assert(triggered, `${menuId} menu bar item is missing`);
    await page.waitFor(`document.querySelector('[data-desktop-popup="${menuId}"]')?.hidden === false`, `${menuId} popup`, 8000);
    const opened = await page.evaluate(`(() => {
      const item = document.querySelector('[data-desktop-item="${itemId}"]');
      if (!item || item.hasAttribute("disabled")) return false;
      item.click();
      return true;
    })()`);
    assert(opened, `${itemId} menu row is missing or disabled`);
  }
  // Only the key is stringified here: activeMenu() is page-side *source*, and JSON.stringify of it
  // would hand Runtime.evaluate a quoted string, making the comparison false for every window.
  await page.waitFor(`${activeMenu()} === ${JSON.stringify(key)}`, `${key} becomes the active window`, 12000);
  await sleep(900);
}

async function commandReach(page) {
  return page.evaluate(`(() => {
    const found = [...document.querySelectorAll(${JSON.stringify(COMMAND)})];
    const paint = (element) => element ? {
      tag: element.tagName.toLowerCase(),
      text: (element.textContent || "").trim().slice(0, 60),
      title: element.getAttribute("title") ?? "",
      visible: element.getClientRects().length > 0,
      disabled: Boolean(element.disabled) || element.getAttribute("aria-disabled") === "true",
      access: element.dataset.desktopItemAccess ?? "",
    } : null;
    const menu = found.find((item) => item.hasAttribute("data-desktop-item-access")) ?? null;
    const toolbar = found.find((item) => !item.hasAttribute("data-desktop-item-access")) ?? null;
    return { menu: paint(menu), toolbar: paint(toolbar), count: found.length };
  })()`);
}

/** Help's two chords are only real if the shortcut catalogue lists them against this command. */
async function shortcutRows(page) {
  // Four controls carry `help.shortcuts`: two are menu rows inside closed popups, where a programmatic
  // click is ignored, and one is a toolbar button the current layout hides. The probes of 2026-12-11
  // (`probe-shortcuts-open.mjs`, `probe-shortcuts-merged.mjs`) show the catalogue opening from the
  // visible Help toolbar button and never from a hidden row, so the witness activates what a user can
  // actually see and records which it was.
  const activate = () => page.evaluate(`(() => {
    const triggers = [...document.querySelectorAll('[data-desktop-command="help.shortcuts"]')];
    const trigger = triggers.find((el) => el.getClientRects().length > 0 && !el.disabled && el.getAttribute("aria-disabled") !== "true");
    if (!trigger) return null;
    trigger.click();
    return { tag: trigger.tagName.toLowerCase(), text: (trigger.textContent || "").trim().slice(0, 40), candidates: triggers.length };
  })()`);
  // What the page holds at the moment of a miss: how many catalogue nodes exist, which are open, which
  // are still attached to the document, and what else is modal. A shell re-render replaces every dialog
  // node it held, so `connected: false` on an open node and a fresh closed node are the same event.
  const census = () => page.evaluate(`(() => {
    const dialogs = [...document.querySelectorAll('dialog[data-desktop-dialog="shortcuts"]')];
    return {
      dialogs: dialogs.map((el) => ({ open: el.open, connected: el.isConnected, rows: el.querySelectorAll("[data-shortcut-id]").length })),
      openModals: [...document.querySelectorAll("dialog[open]")].map((el) =>
        el.dataset.desktopDialog ?? (el.hasAttribute("data-find-dialog") ? "find" : el.tagName.toLowerCase())),
      lang: document.documentElement.lang,
      activeWindow: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    };
  })()`);
  const catalogueOpen = 'Boolean(document.querySelector(\'dialog[data-desktop-dialog="shortcuts"]\')?.open)';
  // Run 10 (merged head `692f59275`) timed out here although `apps/web/src` is byte-identical to the
  // head that passed 9/9 and the served bundle hashes the same as the one on disk. The retry is not a
  // blind second click: the witness waits out the re-render, records the census above, and only then
  // activates again, so the flake stays in the report instead of being smoothed over.
  const first = await activate();
  assert(first, "no visible control runs help.shortcuts");
  await sleep(1200);
  let censusAfterMiss = null;
  let activated = first;
  if (!(await page.evaluate(catalogueOpen))) {
    censusAfterMiss = await census();
    await sleep(1500);
    activated = await activate();
    assert(activated, "no visible control runs help.shortcuts on the second activation");
  }
  await page.waitFor(catalogueOpen, "shortcut catalogue", 10000);
  if (censusAfterMiss) {
    await capture(page, "01b-shortcuts-catalogue-after-retry");
  }
  // The selector is built with single quotes: an escaped double quote inside this template literal
  // collapses to a bare one on the page side, turning the argument into "[data-shortcut-id="" + id.
  // `[open]` is required, not decoration: after a re-render the closed node and the opened one can both
  // exist, and the keyboard line's own witness queries the open one for the same reason.
  const rows = await page.evaluate(`(() => {
    const dialog = document.querySelector('dialog[data-desktop-dialog="shortcuts"][open]');
    return ["shortcut.find", "shortcut.find-next"].map((id) => {
      const row = dialog.querySelector('[data-shortcut-id="' + id + '"]');
      return row ? {
        id,
        keys: row.querySelector("kbd")?.textContent?.trim() ?? "",
        label: (row.querySelector("td")?.textContent ?? "").trim(),
        unavailable: row.classList.contains("is-unavailable"),
      } : { id, keys: "", label: "", unavailable: null };
    });
  })()`);
  await page.evaluate(`(() => {
    document.querySelector('dialog[data-desktop-dialog="shortcuts"][open] .cp-shortcut-footer button')?.click();
    return true;
  })()`);
  await page.waitFor('!document.querySelector(\'dialog[data-desktop-dialog="shortcuts"]\')?.open', "shortcut catalogue closed", 8000);
  await sleep(300);
  return { trigger: activated, rows, catalogueMissAfterFirstClick: Boolean(censusAfterMiss), censusAfterMiss };
}

async function openFind(page, via = "key") {
  await page.evaluate('(() => { document.querySelector("[data-context-menu-portal]")?.remove(); })()');
  if (via === "key") {
    await key(page, "f", "KeyF", 70, 2);
  } else if (via === "chord") {
    await key(page, "e", "KeyE", 69, 1);
    await page.waitFor('Boolean(document.querySelector(\'[data-desktop-popup="edit"]:not([hidden])\'))', "Edit menu after Alt+E", 8000);
    await key(page, "f", "KeyF", 70);
  } else {
    await page.evaluate('(() => { document.querySelector(\'[data-desktop-menu="edit"]\')?.click(); return true; })()');
    await page.waitFor('Boolean(document.querySelector(\'[data-desktop-popup="edit"]\')?.hidden === false)', "Edit menu popup", 8000);
    const clicked = await page.evaluate(`(() => {
      const items = [...document.querySelectorAll(${JSON.stringify(`${COMMAND}[data-desktop-item-access]`)})]
        .filter((item) => item.getClientRects().length > 0 && !item.disabled);
      if (items.length === 0) return false;
      items[0].click();
      return true;
    })()`);
    assert(clicked, "the Edit > Find menu row is missing or disabled");
  }
  await page.waitFor(`Boolean(document.querySelector(${JSON.stringify(DIALOG)}))`, "Find dialog", 10000);
  await sleep(400);
}

async function closeFind(page) {
  await page.evaluate(`(() => { document.querySelector(${JSON.stringify(`${DIALOG} [data-find-action="close"]`)})?.click(); })()`);
  await page.waitFor(`!document.querySelector(${JSON.stringify(DIALOG)})`, "Find dialog closed", 8000);
  await sleep(350);
}

async function findState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return null;
    const text = (selector) => {
      const node = dialog.querySelector(selector);
      return node ? (node.textContent || "").trim() : null;
    };
    const box = dialog.getBoundingClientRect();
    return {
      dir: dialog.getAttribute("dir") ?? "",
      ariaLabel: dialog.getAttribute("aria-label") ?? "",
      windowName: dialog.querySelector("[data-find-window]")?.dataset.findWindow ?? null,
      windowLine: text("[data-find-window]"),
      labels: [...dialog.querySelectorAll(".cp-find-form > label, .cp-find-form legend")].map((node) => (node.textContent ?? "").trim()),
      value: dialog.querySelector("[data-find-value]")?.value ?? null,
      caseChecked: dialog.querySelector("[data-find-case]")?.checked ?? null,
      note: text("[data-find-note]"),
      noteKind: dialog.querySelector("[data-find-note]")?.dataset.findNote ?? null,
      matched: text("[data-find-matched]"),
      current: text("[data-find-current]"),
      counts: text(".cp-find-counts"),
      hits: [...dialog.querySelectorAll("[data-find-hit]")].map((row) => ({
        key: row.dataset.findKey,
        label: (row.querySelector("[data-find-goto]")?.textContent ?? "").trim(),
        field: (row.querySelector(".cp-find-hit-field")?.textContent ?? "").trim(),
        current: row.classList.contains("is-current"),
      })),
      buttons: [...dialog.querySelectorAll("[data-find-action]")].map((button) => ({
        action: button.dataset.findAction,
        text: (button.textContent || "").trim(),
      })),
      overflow: Math.round(box.right - document.documentElement.clientWidth),
      open: Boolean(dialog.open),
    };
  })()`);
}

/** Types a needle (and the case option) into the live dialog, through the input events the app reads. */
async function setCriteria(page, { value, caseSensitive }) {
  const done = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return false;
    const box = dialog.querySelector("[data-find-value]");
    if (!box) return false;
    box.value = ${JSON.stringify(value ?? "")};
    box.dispatchEvent(new Event("input", { bubbles: true }));
    if (${JSON.stringify(caseSensitive !== undefined)}) {
      const toggle = dialog.querySelector("[data-find-case]");
      if (!toggle) return false;
      const wanted = ${JSON.stringify(Boolean(caseSensitive))};
      if (toggle.checked !== wanted) {
        toggle.checked = wanted;
        toggle.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }
    return true;
  })()`);
  assert(done, "the Find dialog lost its value box or its case option");
  await sleep(250);
}

async function press(page, action) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(`${DIALOG} [data-find-action="${action}"]`)});
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `the ${action} control is missing or disabled`);
  await sleep(600);
}

/** The row the activity table currently marks selected, plus which element holds focus. */
function selectedActivity() {
  return `(() => {
    const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id][aria-selected="true"]');
    const active = document.activeElement;
    return {
      id: row?.dataset.activityId ?? null,
      focused: active?.dataset?.activityId ?? (active?.closest?.("tr[data-activity-id]")?.dataset.activityId ?? null),
      tabindex: row?.getAttribute("tabindex") ?? null,
    };
  })()`;
}

async function paintedActivities(page) {
  return page.evaluate(`(() => {
    const rows = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")];
    return rows.map((row) => ({
      id: row.dataset.activityId,
      text: (row.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 120),
    }));
  })()`);
}

async function activityCounts(page) {
  return page.evaluate(`(() => {
    const host = document.querySelector("[data-activity-counts]");
    if (!host) return null;
    return {
      total: Number(host.dataset.countTotal ?? -1),
      visible: Number(host.dataset.countVisible ?? -1),
      search: Number(host.dataset.countSearch ?? -1),
      painted: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
      label: host.querySelector("[data-activity-count]")?.textContent?.trim() ?? "",
    };
  })()`);
}

async function clickControl(page, selector) {
  const clicked = await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element || element.disabled) return false;
    element.click();
    return true;
  })()`);
  assert(clicked, `${selector} is missing or disabled`);
  await sleep(800);
}

function writeReport() {
  const report = {
    kind: "edit-find-v26",
    help: "G57535-02 v26 pages.txt:3011-3029 (printed p.30), 5056-5073 (printed p.63), 2089-2090 (printed p.14)",
    command: "edit.find / edit.find-next",
    keyboardRows: {
      matrix: "docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv",
      editMenu: ["ENG-KEY-K035", "ENG-KEY-K036"],
      shortcuts: ["ENG-KEY-K127", "ENG-KEY-K128"],
      stale: "K035 and K127 still measure focus-into-control:[data-activity-filter], the landing point this unit replaced.",
    },
    baseUrl,
    project: PROJECT,
    // Clause 4: the gate attributes an artifact only to a code state it names itself, and it refuses when
    // gitHead and testedCodeSha disagree.
    gitHead: gitHead(),
    testedCodeSha,
    initialLocale,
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
    const response = params.response ?? {};
    if (response.status < 400) return;
    apiFailures.push({ url: response.url, status: response.status });
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    if (params.request?.method !== "POST") return;
    if (!/\/api\//.test(params.request.url ?? "")) return;
    writes.push({ url: params.request.url, post: (params.request.postData ?? "").slice(0, 200) });
  });

  recoverPage = async () => {
    await page
      .evaluate(`(() => {
        document.querySelectorAll("[data-find-dialog]").forEach((element) => element.remove());
        document.querySelector("[data-wbs-expand-all]")?.click();
        return document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null;
      })()`)
      .catch(() => {});
    await sleep(600);
  };

  try {
    // A fresh browser profile has no session cookie, and the preview answers /app with a redirect to
    // /login, so the first load is opportunistic: loginAsPlanner below is what establishes the session.
    await page.navigate(`${baseUrl}/app?view=live`, null, "first load").catch(() => {});
    await loginAsPlanner(page);
    // The stored locale belongs to the preview user, so an earlier witness can leave this account in
    // Persian; these scenarios quote Help's English strings, and scenario 09 switches to Persian on
    // purpose. The value the run started from is recorded instead of assumed.
    initialLocale = await page.evaluate('(() => document.documentElement.lang ?? "")()');
    await setLanguage(page, "en");
    servedBundle = await page.evaluate(`(async () => {
      // Hash the file the document actually points at, read out of the DOM instead of assumed: the
      // preview serves the bundle at the src in app.html:29 (/dist/main.bundle.js), and an identical
      // copy answers under /dist/web/src/ (same md5 8aca5816888ff76dc8708c2fbe038c26 on 2026-12-11), so
      // a hardcoded path could name bytes the page never loaded.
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

    await scenario("01", "Edit > Find reaches the menu, the rail and the shortcut catalogue", async () => {
      assert(servedBundle && servedBundle.status === 200 && servedBundle.sha256, `the bundle the page loaded is not identified: ${JSON.stringify(servedBundle)}`);
      const reach = await commandReach(page);
      assert(reach.count >= 2, `only ${reach.count} Find controls rendered`);
      assert(reach.menu && !reach.menu.disabled, `menu row is ${JSON.stringify(reach.menu)}`);
      assert(reach.menu.access === "f", `menu access letter is ${JSON.stringify(reach.menu.access)}, Help's Edit > Find is F (pages.txt:2089)`);
      assert(/find/i.test(reach.menu.text), `menu row reads ${JSON.stringify(reach.menu.text)}, Help's word is Find`);
      assert(reach.toolbar && !reach.toolbar.disabled, `toolbar button is ${JSON.stringify(reach.toolbar)}`);
      assert(/find|جست/i.test(reach.toolbar.text + reach.toolbar.title), `toolbar label is ${reach.toolbar.text}`);
      const catalogue = await shortcutRows(page);
      const byId = new Map(catalogue.rows.map((row) => [row.id, row]));
      const find = byId.get("shortcut.find");
      const next = byId.get("shortcut.find-next");
      assert(find && find.keys === "Ctrl+F", `the catalogue lists Find as ${JSON.stringify(find)}, Help's hot key page binds Ctrl+F (pages.txt:5056-5060)`);
      assert(next && next.keys === "F3", `the catalogue lists Find Next as ${JSON.stringify(next)}, Help's hot key page binds F3 (pages.txt:5070-5073)`);
      assert(find.unavailable === false && next.unavailable === false, `the catalogue marks the pair unavailable: ${JSON.stringify(catalogue)}`);
      await capture(page, "01-edit-find-reach");
      return {
        menu: reach.menu.text,
        access: reach.menu.access,
        toolbar: reach.toolbar.text,
        toolbarTitle: reach.toolbar.title,
        controls: reach.count,
        catalogueTrigger: `${catalogue.trigger.tag}:${catalogue.trigger.text}/${catalogue.trigger.candidates}`,
        catalogue: catalogue.rows.map((row) => `${row.id}=${row.keys}`),
        catalogueRetry: catalogue.catalogueMissAfterFirstClick ? catalogue.censusAfterMiss : null,
      };
    });

    await scenario("02", "Ctrl+F opens the dialog for the active window, not the activity filter", async () => {
      await openWindow(page, "calendars");
      await page.waitFor('Boolean(document.querySelector("[data-calendar-row]"))', "calendar rows", 15000);
      const filterBefore = await page.evaluate('(() => document.querySelector("[data-activity-filter]")?.value ?? null)()');
      await key(page, "f", "KeyF", 70, 2);
      await page.waitFor(`Boolean(document.querySelector(${JSON.stringify(DIALOG)}))`, "Find dialog on Ctrl+F", 10000);
      await sleep(400);
      const state = await findState(page);
      const menu = await page.evaluate(activeMenu());
      assert(state, "Ctrl+F opened no dialog");
      assert(menu === "calendars", `the active window moved to ${menu}`);
      assert(/calendar/i.test(state.windowName ?? ""), `the dialog searches ${JSON.stringify(state.windowName)}, the active window is calendars`);
      assert(/search in window/i.test(state.windowLine ?? ""), `the dialog line is ${JSON.stringify(state.windowLine)}`);
      assert(state.labels.some((label) => /find value/i.test(label)), `labels are ${state.labels.join(" | ")}`);
      assert(state.labels.some((label) => /match case/i.test(label)), `labels are ${state.labels.join(" | ")}`);
      assert(state.buttons.map((button) => button.action).join(",") === "find,next,close", `buttons are ${JSON.stringify(state.buttons)}`);
      const filterAfter = await page.evaluate('(() => document.querySelector("[data-activity-filter]")?.value ?? null)()');
      assert(filterAfter === filterBefore, `the activity quick-search changed from ${filterBefore} to ${filterAfter}`);
      await capture(page, "02-find-in-register-window");
      await closeFind(page);
      return { window: state.windowName, line: state.windowLine, labels: state.labels, buttons: state.buttons.map((button) => button.action), filter: filterAfter };
    });

    await scenario("03", "Find reaches an activity row the table has not painted, and the reveal opens its branch", async () => {
      await openWindow(page, "schedule");
      await clickControl(page, "[data-wbs-expand-all]");
      const counts = await activityCounts(page);
      assert(counts, "the activity table publishes no counts");
      const before = await paintedActivities(page);
      assert(before.length >= 3, `only ${before.length} activity rows are painted`);
      const target = before[before.length - 1];
      await clickControl(page, "[data-wbs-collapse-all]");
      const hidden = await paintedActivities(page);
      assert(!hidden.some((row) => row.id === target.id), `${target.id} stayed painted after collapse; the scenario needs a hidden row`);
      assert(hidden.length < before.length, `collapse painted ${hidden.length} of ${before.length} rows`);
      const writesBefore = writes.length;
      await openFind(page);
      await setCriteria(page, { value: target.id });
      await press(page, "find");
      const state = await findState(page);
      const hit = state.hits.find((entry) => entry.key === `activity:${target.id}`);
      assert(hit, `the collapsed row ${target.id} is not in ${JSON.stringify(state.hits.map((entry) => entry.key))}`);
      assert(Number(state.matched) >= 1, `the dialog reports ${state.matched} matches for a row that exists in the model`);
      // Find reveals its first hit, and the hit set matches the id as a *substring* (an id like A200 is
      // contained in A2001), so the scenario steps to the exact row through that hit's own goto button.
      const gotoIndex = state.hits.indexOf(hit);
      const stepped = await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(`${DIALOG} [data-find-goto="${gotoIndex}"]`)});
        button?.click();
        return Boolean(button);
      })()`);
      assert(stepped, `the dialog rendered no goto control for hit ${gotoIndex}`);
      await sleep(900);
      const revealed = await page.evaluate(selectedActivity());
      const diag = await page.evaluate(`(() => {
        const grid = document.querySelector("#cp-activity-grid");
        const rows = [...(grid ? grid.querySelectorAll("tbody tr[data-activity-id]") : [])];
        const dialog = document.querySelector("[data-find-dialog]");
        return {
          painted: rows.length,
          hasTarget: rows.some((row) => row.dataset.activityId === ${JSON.stringify(target.id)}),
          selectedAnywhere: [...document.querySelectorAll('tr[data-activity-id][aria-selected="true"]')]
            .map((row) => row.dataset.activityId).slice(0, 3),
          active: document.activeElement?.dataset?.activityId ?? document.activeElement?.tagName ?? null,
          dialogOpen: Boolean(dialog && dialog.open),
          activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
        };
      })()`);
      assert(revealed.id === target.id, `the reveal selected ${JSON.stringify(revealed.id)}, expected ${target.id}; ${JSON.stringify(diag)}`);
      const after = await paintedActivities(page);
      assert(after.some((row) => row.id === target.id), `${target.id} is still unpainted after the reveal`);
      // A modal <dialog> owns the focus and the browser will not move activeElement out of it, so the
      // row cannot be focused while the hit list is being read: what the reveal must do is select the
      // row, open its branch, and leave the dialog intact. Focus-follows-the-row is witnessed in
      // scenario 04, where Find Next runs after the dialog has closed.
      const focusStaysInDialog = await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-find-dialog]");
        return { inside: Boolean(dialog && dialog.contains(document.activeElement)), open: Boolean(dialog && dialog.open) };
      })()`);
      assert(focusStaysInDialog.inside, `the dialog kept focus: ${JSON.stringify(focusStaysInDialog)}`);
      assert(focusStaysInDialog.open, `the reveal dismissed the dialog: ${JSON.stringify(focusStaysInDialog)}`);
      assert(writes.length === writesBefore, `Find caused ${writes.length - writesBefore} API writes`);
      await capture(page, "03-find-reveals-unpainted-row");
      await closeFind(page);
      await clickControl(page, "[data-wbs-expand-all]");
      return {
        counts,
        paintedBefore: before.length,
        paintedCollapsed: hidden.length,
        target: { id: target.id, text: target.text.slice(0, 60) },
        hitField: hit.field,
        paintedAfterReveal: after.length,
        reveal: diag,
        apiWrites: writes.length - writesBefore,
      };
    });

    await scenario("04", "Find Next walks the occurrences and wraps after the dialog is closed", async () => {
      const painted = await paintedActivities(page);
      const tokens = painted.slice(0, 8).flatMap((row) => (row.text.match(/[A-Za-z][A-Za-z-]{2,}/gu) ?? []).slice(0, 2));
      let picked = null;
      const tried = [];
      await openFind(page);
      for (const candidate of [...new Set(tokens)]) {
        await setCriteria(page, { value: candidate });
        await press(page, "find");
        const state = await findState(page);
        const matched = Number(state.matched ?? 0);
        tried.push(`${candidate}=${matched}`);
        // A bounded result set keeps the walk-and-wrap loop observable; the needle itself is data, not
        // the claim, so any token that produces several real occurrences proves the same rule.
        if (matched >= 3 && matched <= 12) {
          picked = { candidate, matched, keys: state.hits.map((hit) => hit.key), current: state.current };
          break;
        }
      }
      assert(picked, `no token among ${tried.join(", ")} matched between three and twelve rows`);
      assert(Number(picked.current) === 1, `the first Find left the current marker at ${picked.current}`);
      const revealedFirst = await page.evaluate(selectedActivity());
      assert(revealedFirst.id === picked.keys[0].slice("activity:".length), `the first hit revealed ${JSON.stringify(revealedFirst.id)}`);
      await closeFind(page);
      const order = [];
      const focused = [];
      for (let step = 0; step < picked.keys.length; step += 1) {
        await key(page, "F3", "F3", 114);
        const row = await page.evaluate(selectedActivity());
        order.push(row.id);
        focused.push(row.focused);
      }
      const expected = picked.keys.slice(1).map((key) => key.slice("activity:".length)).concat(picked.keys[0].slice("activity:".length));
      assert(order.length === expected.length, `F3 answered ${order.length} times, expected ${expected.length}`);
      assert(order.every((id, index) => id === expected[index]), `F3 walked ${JSON.stringify(order)}, the hit order wrapped is ${JSON.stringify(expected)}`);
      // With the dialog closed the revealed row is the keyboard's row, so the next F3 and any arrow key
      // continue from where Find left the user.
      assert(focused.every((id) => id !== null), `F3 left the focus off the row: ${JSON.stringify(focused)}`);
      await capture(page, "04-find-next-wraps");
      return { needle: picked.candidate, matched: picked.matched, hitKeys: picked.keys, f3Order: order, f3Focused: focused, candidates: tried };
    });

    await scenario("05", "Match case is the user's choice, and changes the result set", async () => {
      const painted = await paintedActivities(page);
      const words = [...new Set(painted.slice(0, 6).flatMap((row) => (row.text.match(/[A-Za-z][a-z]{2,}/gu) ?? []).slice(0, 3)))];
      assert(words.length, "the painted rows hold no word to test case on");
      // The needle is data, not the claim: any word the rows spell one way proves that the option the
      // dialog exposes decides the result set. Candidates are tried until one separates the two modes.
      const attempts = [];
      let picked = null;
      await openFind(page);
      for (const word of words) {
        const needle = word.toLowerCase() === word ? word.toUpperCase() : word.toLowerCase();
        await setCriteria(page, { value: needle, caseSensitive: false });
        await press(page, "find");
        const insensitive = await findState(page);
        await setCriteria(page, { value: needle, caseSensitive: true });
        await press(page, "find");
        const sensitive = await findState(page);
        attempts.push(`${needle}: ${insensitive.matched} -> ${sensitive.matched}`);
        if (insensitive.hits.length > sensitive.hits.length) {
          picked = { needle, insensitive, sensitive };
          break;
        }
      }
      assert(picked, `Match case never changed the result set (${attempts.join(", ")})`);
      const { needle, insensitive, sensitive } = picked;
      assert(insensitive.hits.length >= 1, `${needle} matched nothing even without case`);
      await capture(page, "05-find-match-case");
      await closeFind(page);
      return { needle, insensitive: insensitive.matched, sensitive: sensitive.matched, sensitiveNote: sensitive.noteKind, attempts };
    });

    await scenario("06", "a blank value refuses, an absent value says so, and neither writes", async () => {
      const writesBefore = writes.length;
      await openFind(page);
      await setCriteria(page, { value: "   " });
      await press(page, "find");
      const blank = await findState(page);
      assert(blank.noteKind === "blank", `a blank needle produced ${JSON.stringify(blank.noteKind)}: ${blank.note}`);
      assert(/enter a value/i.test(blank.note ?? ""), `the refusal reads ${JSON.stringify(blank.note)}`);
      assert(blank.hits.length === 0, "the blank refusal still listed rows");
      await setCriteria(page, { value: "zz-util002d-no-such-value" });
      await press(page, "find");
      const none = await findState(page);
      assert(none.noteKind === "none", `an absent needle produced ${JSON.stringify(none.noteKind)}`);
      assert(/no occurrence in this window/i.test(none.note ?? ""), `the refusal reads ${JSON.stringify(none.note)}`);
      assert(none.hits.length === 0 && none.matched === null, `the empty result still reported ${none.matched} matches`);
      assert(writes.length === writesBefore, `Find caused ${writes.length - writesBefore} API writes`);
      await capture(page, "06-find-refusals");
      await closeFind(page);
      return { blank: blank.note, none: none.note, apiWrites: writes.length - writesBefore };
    });

    await scenario("07", "a register window searches its own rows and names the cell that matched", async () => {
      await openWindow(page, "calendars");
      await page.waitFor('Boolean(document.querySelector("[data-calendar-row]"))', "calendar rows", 15000);
      const rows = await page.evaluate(`(() => {
        const rows = [...document.querySelectorAll("[data-calendar-row]")];
        return rows.map((row, index) => ({
          index,
          id: row.dataset.calendarId ?? "",
          cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").replace(/\\s+/g, " ").trim()),
        }));
      })()`);
      assert(rows.length >= 2, `the calendars window painted ${rows.length} rows`);
      const needle = (rows[0].cells[1] ?? rows[0].cells[0]).split(/[^A-Za-z0-9]+/u).filter((part) => part.length >= 4)[0];
      assert(needle, `no searchable text in ${JSON.stringify(rows[0].cells)}`);
      await openFind(page);
      await setCriteria(page, { value: needle });
      await press(page, "find");
      const state = await findState(page);
      const hit = state.hits[0];
      assert(hit, `the calendars window found no ${needle} in ${JSON.stringify(rows.map((row) => row.cells))}`);
      assert(/^row:\d+$/u.test(hit.key), `a register hit must name its row index, got ${hit.key}`);
      assert(hit.field.includes(needle) || hit.label.includes(needle), `the hit is ${JSON.stringify(hit)}`);
      assert(state.windowName && !/activit|schedule/i.test(state.windowName), `the dialog claims the window is ${JSON.stringify(state.windowName)}`);
      await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(`${DIALOG} [data-find-goto="${state.hits.indexOf(hit)}"]`)});
        button?.click();
        return true;
      })()`);
      await sleep(700);
      const selected = await page.evaluate(`(() => {
        const row = document.querySelector('[data-calendar-row][aria-selected="true"]');
        return row ? { id: row.dataset.calendarId ?? "", cls: row.className } : null;
      })()`);
      assert(selected, "the reveal left no calendar row selected");
      assert(selected.id === rows[Number(hit.key.slice(4))].id, `the reveal selected ${selected.id}, the hit named ${rows[Number(hit.key.slice(4))].id}`);
      await capture(page, "07-find-register-rows");
      await closeFind(page);
      return { window: state.windowName, needle, rows: rows.length, hits: state.hits.length, hit, selected };
    });

    await scenario("08", "the WBS window searches code and name and selects the node", async () => {
      await openWindow(page, "wbs");
      await page.waitFor('Boolean(document.querySelector("tr[data-wbs-id]"))', "wbs rows", 15000);
      const painted = await page.evaluate(`(() => {
        const rows = [...document.querySelectorAll("tr[data-wbs-id]")];
        return rows.map((row) => ({
          id: row.dataset.wbsId,
          code: (row.querySelector(".cp-wbs-code-cell")?.textContent ?? "").trim(),
          name: (row.querySelector(".cp-wbs-node")?.textContent ?? "").trim(),
          revision: (row.querySelector(".cp-wbs-revision-cell")?.textContent ?? "").trim(),
          text: (row.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 80),
        }));
      })()`);
      assert(painted.length >= 2, `the WBS window painted ${painted.length} rows`);
      // The needle is read out of the two cells the register paints, not out of the row's whole text: a
      // bare text scrape also returns the revision column, and this scenario has to prove that the code
      // it shows is the code the search knows.
      const first = painted[0];
      assert(first.code, `the WBS register painted a row with no code cell: ${JSON.stringify(first)}`);
      await openFind(page);
      await setCriteria(page, { value: first.code });
      await press(page, "find");
      const state = await findState(page);
      assert(state.hits.length >= 1, `the WBS window found no ${first.code}: ${JSON.stringify(state)}`);
      assert(state.hits.some((hit) => hit.key === `wbs:${first.id}`), `the row whose code cell reads ${first.code} is not among ${JSON.stringify(state.hits.map((hit) => hit.key))}`);
      assert(state.hits.every((hit) => /^wbs:/u.test(hit.key)), `WBS hits must be node keys, got ${JSON.stringify(state.hits.map((hit) => hit.key))}`);
      assert(/wbs|structure/i.test(state.windowName ?? ""), `the dialog claims the window is ${JSON.stringify(state.windowName)}`);
      // The register paints a revision column too, and Help's Find searches "a value you specify in the
      // active window" — a value the window shows must be findable in it, not only the identity fields.
      assert(first.revision, `the register painted no revision cell: ${JSON.stringify(first)}`);
      await setCriteria(page, { value: first.revision });
      await press(page, "find");
      const byColumn = await findState(page);
      assert(byColumn.hits.some((hit) => hit.key === `wbs:${first.id}`), `the displayed value ${first.revision} is not findable: ${JSON.stringify(byColumn.noteKind)}`);
      await setCriteria(page, { value: first.code });
      await press(page, "find");
      const again = await findState(page);
      const paintedIds = new Set(painted.map((row) => row.id));
      const modelOnly = again.hits.filter((hit) => !paintedIds.has(hit.key.slice("wbs:".length)));
      const target = again.hits.find((hit) => paintedIds.has(hit.key.slice("wbs:".length))) ?? again.hits[0];
      await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(`${DIALOG} [data-find-goto="${again.hits.indexOf(target)}"]`)});
        button?.click();
        return true;
      })()`);
      await sleep(800);
      const wbsId = target.key.slice("wbs:".length);
      const selected = await page.evaluate(`(() => {
        const row = document.querySelector('tr[data-wbs-id="${wbsId}"]');
        const node = document.querySelector('.cp-wbs-node[data-wbs-id="${wbsId}"]');
        return {
          row: row ? { selected: row.getAttribute("aria-selected"), cls: row.className } : null,
          node: node ? { current: node.getAttribute("aria-current"), cls: node.className } : null,
        };
      })()`);
      assert(selected.node && /is-selected/.test(selected.node.cls), `the reveal left the WBS node at ${JSON.stringify(selected)}`);
      assert(selected.node.current === "true", `aria-current is ${JSON.stringify(selected.node.current)}`);
      await capture(page, "08-find-wbs-node");
      await closeFind(page);
      return { code: first.code, revision: first.revision, window: state.windowName, painted: painted.length, hits: state.hits.length, columnHits: byColumn.hits.length, hitsOutsidePaintedRows: modelOnly.length, target: target.key };
    });

    await scenario("09", "the Persian dialog reads right-to-left and carries no English string", async () => {
      await openWindow(page, "schedule");
      await setLanguage(page, "fa");
      await openFind(page, "menu");
      const state = await findState(page);
      assert(state.dir === "rtl", `direction is ${state.dir}`);
      assert(/جست/i.test(state.labels.join(" ") + state.ariaLabel), `labels are ${state.labels.join(" | ")} / ${state.ariaLabel}`);
      assert(state.buttons.every((button) => /[؀-ۿ]/.test(button.text)), `buttons are ${JSON.stringify(state.buttons.map((button) => button.text))}`);
      assert(!/Find Next|Match case|Search in window/i.test(JSON.stringify(state)), "an English UI string survived in the Persian dialog");
      await setCriteria(page, { value: "zz-no-value-here" });
      await press(page, "find");
      const none = await findState(page);
      assert(none.noteKind === "none", `the blank refusal path broke in Persian: ${JSON.stringify(none.noteKind)}`);
      assert(/هیچ موردی در این پنجره پیدا نشد/u.test(none.note ?? ""), `the refusal reads ${JSON.stringify(none.note)}`);
      assert(/[؀-ۿ]/.test(none.windowLine ?? ""), `the window line is ${JSON.stringify(none.windowLine)}`);
      assert(state.overflow <= 1, `the dialog overflows by ${state.overflow}px`);
      await capture(page, "09-find-fa-rtl");
      await closeFind(page);
      await setLanguage(page, "en");
      return { dir: state.dir, labels: state.labels, buttons: state.buttons.map((button) => button.text), note: none.note };
    });

    const failed = scenarios.filter((entry) => entry.status === "fail");
    if (failed.length) {
      process.exitCode = 1;
      log(`\n${scenarios.length - failed.length}/${scenarios.length} edit-find scenarios passed, ${failed.length} failed: ${failed.map((entry) => entry.id).join(", ")}`);
    } else {
      log(`\nAll ${scenarios.length} edit-find scenarios passed`);
    }
  } catch (error) {
    exceptions.push(String(error && error.stack ? error.stack : error));
    // The crash has to reach the list the verdict is computed from, or an aborted run writes a
    // passing artifact: this catch sits in main while the stamp lives in writeReport, which is why
    // the same-shape rule from batch 8 could not see it.
    scenarios.push({ id: "edit-find-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
    process.exitCode = 1;
  } finally {
    if (witness) await witness.stop();
    writeReport();
    await chrome.stop();
  }
}

await main();
