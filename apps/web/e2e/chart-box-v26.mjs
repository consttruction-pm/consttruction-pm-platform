#!/usr/bin/env node
/**
 * Version 26 View > Chart Box Template acceptance (CB-22).
 *
 * Help v26 gives this command a dialog of its own: "Alt-V, X  Chart Box Template"
 * (docs/reference/help/engineering-v26/pages.txt:2119), the row on the Top Layout Toolbar
 * (:3252), the procedure "To change the displayed information, choose View, Chart Box Template,
 * then an information type" (:7180), and the dialog paragraph that names the controls - Sample Box
 * "in the order in which they will appear in the box", Field Name, Width, Height, Total Width, Add,
 * Delete, Shift Up, Shift Down (:29783-29795).
 *
 * This harness therefore never asserts that a label exists. It reads the row off the live View menu,
 * raises the dialog through real CDP key events and through a click on the toolbar control Help names,
 * and then follows each documented control through to
 * the box the WBS chart paints, and back out of the browser to the layout the server stored. The
 * stored answer is read over HTTP from the same route the client wrote, so a claim about persistence
 * is a claim about the server, not about a variable in the page.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/chart-box-v26.mjs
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
const outDir = join(artifactsDir, "chart-box-v26");
// The whole directory belongs to this run: frames from an earlier run beside a fresh JSON would
// credit pictures to a run that never took them.
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });

// Which bytes the browser was served is a fact the artifact carries. The preview serves
// apps/web/dist/web/src/*.bundle.js rather than the TypeScript, so a stale bundle is the one way
// this file could report green about code that no longer exists.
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
      if (response.ok) served = createHash("sha256").update(new Uint8Array(await response.arrayBuffer())).digest("hex");
    } catch {
      served = null;
    }
    servedBundles.push({ name: entry.name, diskSha256: entry.sha256, servedSha256: served, matchesDisk: served === entry.sha256 });
  }
  const drifted = servedBundles.filter((entry) => !entry.matchesDisk);
  if (drifted.length) throw new Error(`SERVED_BUNDLE_NOT_CHECKOUT: ${drifted.map((entry) => entry.name).join(", ")}`);
}

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiCalls = [];
// Every layout POST the page issued, with the revision it posted, the scenario it issued it in and the
// bundle functions that asked for it. One Apply has to be one accepted write; this is the only record
// that can say so, because a 409 leaves the page looking correct while it burns a revision.
const layoutWrites = [];
let currentScenario = "setup";
const confirmPrompts = [];
const scenarios = [];
const screenshots = [];
const reentryLog = [];
const cleanup = [];
// The layout routes the last storedLayout() read checked, kept for the message needStored() raises.
let lastStoredTried = [];

const PROJECT = "preview-rps-01";
const DIALOG = 'dialog[data-desktop-dialog="chart-box-template"]';
const LAYOUT_PATH_FRAGMENT = "/p6/layouts";

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}, notes = []) {
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...(notes.length ? { notes } : {}), ...details });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

// A scenario that fails halfway still has to say what the page held at that moment, otherwise the
// artifact shows an assertion string and the next run starts from a guess.
let notes = [];
function note(label, value) {
  notes.push({ [label]: value });
  log(`  note ${label}: ${JSON.stringify(value)}`);
}

const failures = [];
// Set once the page exists: put the shell back into a state the next row can use, so a scenario that
// died with its dialog open cannot also make the following rows red.
let recover = async () => {};

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  notes = [];
  currentScenario = id;
  const writesFrom = layoutWrites.length;
  try {
    const details = (await body()) ?? {};
    // Each row carries the layout writes it issued, with the revision it posted and the status it got.
    details.layoutWrites = writeLedger().slice(writesFrom);
    const rejected = details.layoutWrites.filter((write) => (write.status ?? 0) >= 400);
    assert(!rejected.length, `${id} issued ${rejected.length} layout write(s) the server refused: ${JSON.stringify(rejected.map((write) => [write.revision, write.status, write.signature, write.initiatedBy]))}`);
    record(id, name, "pass", details, notes);
  } catch (error) {
    record(id, name, "fail", {
      error: String(error && error.stack ? error.stack : error),
      layoutWrites: writeLedger().slice(writesFrom),
    }, notes);
    await recover().catch(() => {});
    // Later scenarios start from whatever the page holds, so one red row must not hide the seven
    // that follow it; the run still exits non-zero because `failures` is checked at the end.
    failures.push({ id, error: String(error && error.message ? error.message : error) });
  }
}

let shotIndex = 0;
const framesMissing = [];
async function capture(page, name) {
  shotIndex += 1;
  const file = `chart-box-v26/${String(shotIndex).padStart(2, "0")}-${name}.png`;
  const wrote = await page
    .screenshot(file)
    .then(() => existsSync(join(artifactsDir, file)))
    .catch(() => false);
  if (wrote) screenshots.push(file);
  else framesMissing.push(file);
  return file;
}

function writes() {
  return apiCalls.filter((call) => call.kind === "request" && call.method === "POST" && call.url.includes(LAYOUT_PATH_FRAGMENT)).length;
}

/**
 * Wait for the page's layout writes to stop arriving, then report how many were issued since a baseline.
 * The baseline has to be read before the click that caused them: a publish starts the moment the control
 * is pressed, so a count taken afterwards has already swallowed it - which is how the first version of
 * this gate scored the priming submit as zero writes. A publish still in flight when the count is read
 * belongs to this action too, which is exactly how the duplicate the serial publish turned away from a
 * 409 was almost missed.
 */
async function settleWrites(page, { since = writes(), quietMs = 900, maxMs = 8000 } = {}) {
  let last = writes();
  let stableSince = Date.now();
  const until = Date.now() + maxMs;
  while (Date.now() < until) {
    await sleep(300);
    const now = writes();
    if (now !== last) {
      last = now;
      stableSince = Date.now();
      continue;
    }
    if (Date.now() - stableSince >= quietMs) break;
  }
  return { issued: last - since, total: last };
}

/** The revision the layout route holds, polled until it stops moving so an in-flight publish is counted. */
async function settledRevision(page) {
  let last = null;
  let stable = 0;
  for (let attempt = 0; attempt < 14 && stable < 2; attempt += 1) {
    const current = (await storedLayout(page).catch(() => null))?.revision ?? null;
    if (current === last) stable += 1;
    else { last = current; stable = 0; }
    await sleep(220);
  }
  return last;
}

/** Each layout POST paired with the status the layout route answered it with. */
function writeLedger() {
  return layoutWrites.map((write) => {
    const answer = apiCalls.find((call) => call.kind === "response" && call.requestId === write.requestId);
    return {
      ...write,
      status: answer?.status ?? null,
      // How long the page waited on this write. The race CB-22 found is only visible as an overlap: a
      // later Apply issued while this figure still covers the gap between the two clicks.
      ...(answer && typeof answer.at === "number" && typeof write.at === "number" ? { inFlightMs: answer.at - write.at } : {}),
    };
  });
}

/** Every layout route this session has touched, oldest first. */
function layoutUrls() {
  return [...new Set(apiCalls.filter((call) => call.url.includes(LAYOUT_PATH_FRAGMENT)).map((call) => call.url))];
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
 * A real key event through CDP, not a synthetic KeyboardEvent: the scored claim (ENG-KEY-K051) is
 * about the shell's chord router, so the browser must deliver the chord. CDP's modifier bitmask puts
 * Alt at 1. Both halves carry the same payload because the shell routes on `event.key`.
 */
async function pressKey(page, event) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", ...event });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...event });
  await sleep(160);
}

const KEY = {
  altV: { key: "v", code: "KeyV", windowsVirtualKeyCode: 86, nativeVirtualKeyCode: 86, modifiers: 1 },
  x: { key: "x", code: "KeyX", windowsVirtualKeyCode: 88, nativeVirtualKeyCode: 88 },
};

async function focusShellMenu(page, menuId) {
  // Quoting the selector here instead of around an interpolation inside the page script: an attribute
  // value needs its own double quotes, and hand-assembling them is how a stray `"]` reached the page.
  const menuSelector = JSON.stringify(`[data-desktop-menu="${menuId}"]`);
  const focused = await page.evaluate(`(() => {
    const trigger = [...document.querySelectorAll(${menuSelector})]
      .find((element) => element.getClientRects().length > 0);
    if (!trigger) return "no menubar trigger";
    trigger.focus();
    return document.activeElement === trigger ? "menubar trigger" : "focus refused";
  })()`);
  assert(focused === "menubar trigger", `could not focus the ${menuId} menu for the chord: ${focused}`);
}

/** Drive the View menubar trigger to "open" - a bare click would toggle an already-open menu. */
async function openViewMenu(page) {
  const res = await page.evaluate(`(() => {
    const findTrigger = () => [...document.querySelectorAll('[data-desktop-menu="view"]')]
      .find((element) => element.getClientRects().length > 0);
    const isOpen = () => {
      const popup = document.querySelector('[data-desktop-popup="view"]');
      return Boolean(popup && !popup.hidden && popup.getClientRects().length > 0);
    };
    const trigger = findTrigger();
    if (!trigger) return { ok: false, why: "no View trigger" };
    if (trigger.getAttribute("aria-expanded") === "true") trigger.click();
    if (!isOpen()) trigger.click();
    return { ok: isOpen(), expanded: trigger.getAttribute("aria-expanded") };
  })()`);
  assert(res.ok, `View menu did not open: ${JSON.stringify(res)}`);
  await sleep(200);
}

async function viewRowModel(page) {
  return page.evaluate(`(() => {
    const row = document.querySelector('[data-desktop-item="view.chart-box"]');
    if (!row) return null;
    const items = [...document.querySelectorAll('[data-desktop-popup="view"] [data-desktop-item]')];
    return {
      id: row.getAttribute("data-desktop-item"),
      access: row.getAttribute("data-desktop-item-access") ?? "",
      command: row.getAttribute("data-desktop-command") ?? "",
      icon: row.querySelector("[data-cp-icon]")?.getAttribute("data-cp-icon") ?? "",
      label: (row.textContent || "").trim().replace(/\\s+/g, " "),
      visible: row.getClientRects().length > 0,
      disabled: row.hasAttribute("disabled"),
      position: items.indexOf(row),
      afterFontRow: items.findIndex((item) => item.getAttribute("data-desktop-item") === "view.font-row"),
    };
  })()`);
}

/**
 * Help's Top Layout Toolbar row "Chart Box Template" (pages.txt:3252-3253) is a toolbar control, not
 * a menu row, so the rail is read as the page renders it: which copy of the control exists (the bar
 * keeps a second one inside its "More" popup), which group it belongs to, and what it is bound to.
 */
async function railRowModel(page) {
  return page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-toolbar-command="toolbar.chart-box"]')];
    const bar = buttons.find((button) => button.closest(".cp-toolbar-scroll"));
    if (!bar) return { present: false, copies: buttons.length, inPopupOnly: buttons.length > 0 };
    const group = bar.closest("[data-toolbar-group]");
    return {
      present: true,
      copies: buttons.length,
      visible: bar.getClientRects().length > 0,
      command: bar.getAttribute("data-desktop-command") ?? "",
      label: (bar.textContent || "").trim().replace(/\\s+/g, " "),
      title: bar.getAttribute("title") ?? "",
      disabled: bar.hasAttribute("disabled"),
      group: group?.getAttribute("data-toolbar-group") ?? "",
      icon: bar.querySelector("[data-cp-icon]")?.getAttribute("data-cp-icon") ?? "",
    };
  })()`);
}

/** Open the dialog through a real click on the toolbar control, the path the toolbar row claims. */
async function openDialogByRail(page) {
  if ((await dialogState(page)).open) assert(await closeDialog(page), "the dialog left open by the previous scenario would not close");
  await ensureChartView(page);
  const writesBeforeOpen = writes();
  const clicked = await page.evaluate(`(() => {
    const bar = [...document.querySelectorAll('[data-toolbar-command="toolbar.chart-box"]')]
      .find((button) => button.closest(".cp-toolbar-scroll"));
    if (!bar) return "missing";
    if (bar.hasAttribute("disabled")) return "disabled";
    bar.scrollIntoView({ block: "center", inline: "center" });
    bar.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `toolbar Chart Box control: ${clicked}`);
  await page.waitForSelector(`${DIALOG}[open]`, "chart-box-template dialog raised from the Top Layout Toolbar", 15000);
  await sleep(350);
  return { state: await dialogState(page), writesBeforeOpen };
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return { present: false, open: false };
    const text = (selector) => dialog.querySelector(selector)?.textContent?.trim().replace(/\\s+/g, " ") ?? "";
    const rows = [...dialog.querySelectorAll("[data-chart-box-row]")].map((row) => ({
      field: row.getAttribute("data-chart-box-row"),
      // The rendered attribute beside the live property: a number input whose .value differs from
      // its value="" attribute was rewritten after the render - the browser's own form restore does
      // that too - and that is the one case where the grid can disagree with the Total Width the
      // same render pass wrote.
      widthAttr: row.querySelector("[data-chart-box-width]")?.getAttribute("value") ?? null,
      heightAttr: row.querySelector("[data-chart-box-height]")?.getAttribute("value") ?? null,
      width: Number(row.querySelector("[data-chart-box-width]")?.value ?? -1),
      height: Number(row.querySelector("[data-chart-box-height]")?.value ?? -1),
      widthLimits: {
        min: Number(row.querySelector("[data-chart-box-width]")?.getAttribute("min") ?? -1),
        max: Number(row.querySelector("[data-chart-box-width]")?.getAttribute("max") ?? -1),
      },
      heightLimits: {
        min: Number(row.querySelector("[data-chart-box-height]")?.getAttribute("min") ?? -1),
        max: Number(row.querySelector("[data-chart-box-height]")?.getAttribute("max") ?? -1),
      },
      checked: Boolean(row.querySelector("[data-chart-box-selected]")?.checked),
    }));
    const button = (value) => dialog.querySelector('[name="chartBoxAction"][value="' + value + '"]');
    const describe = (value) => {
      const item = button(value);
      return item ? { present: true, disabled: item.disabled, label: (item.textContent || "").trim() } : { present: false };
    };
    return {
      present: true,
      open: dialog.open,
      title: text("h2"),
      rows,
      total: Number(dialog.querySelector("[data-chart-box-total]")?.getAttribute("data-chart-box-total") ?? -1),
      totalText: text("[data-chart-box-total]"),
      totalLabel: text("tfoot th"),
      sampleOrder: [...dialog.querySelectorAll("[data-chart-box-sample-line]")].map((line) => line.getAttribute("data-chart-box-sample-line")),
      // The sample lines carry their width in an inline style written in the same render pass as the
      // inputs, so they say which of the two the model actually produced.
      sampleStyles: [...dialog.querySelectorAll("[data-chart-box-sample-line]")].map((line) => [line.getAttribute("data-chart-box-sample-line"), line.getAttribute("style")]),
      dialogs: document.querySelectorAll(${JSON.stringify(DIALOG)}).length,
      sampleNode: dialog.querySelector("[data-chart-box-sample]")?.getAttribute("style") ?? "",
      sampleTotal: Number(dialog.querySelector("[data-chart-box-sample]")?.getAttribute("data-chart-box-sample-total") ?? -1),
      addOptions: [...(dialog.querySelector("[data-chart-box-add-field]")?.options ?? [])].map((option) => option.value).filter(Boolean),
      add: describe("add"),
      delete: describe("delete"),
      shiftUp: describe("shift-up"),
      shiftDown: describe("shift-down"),
      legends: [...dialog.querySelectorAll("fieldset legend")].map((legend) => legend.textContent.trim()),
      headers: [...dialog.querySelectorAll("thead th")].map((head) => head.textContent.trim()),
    };
  })()`);
}

/** The chart box as the product paints it, read off the WBS window's own markup. */
async function paintedBox(page) {
  return page.evaluate(`(() => {
    const chart = document.querySelector(".cp-wbs-window [data-wbs-chart]");
    if (!chart) return { mounted: false };
    const node = chart.querySelector(".cp-wbs-chart-node");
    if (!node) return { mounted: true, empty: true };
    return {
      mounted: true,
      nodes: chart.querySelectorAll(".cp-wbs-chart-node").length,
      order: [...node.querySelectorAll(".cp-wbs-chart-line[data-wbs-chart-field]")].map((line) => line.getAttribute("data-wbs-chart-field")),
      sizes: [...node.querySelectorAll(".cp-wbs-chart-line[data-wbs-chart-field]")].map((line) => ({
        field: line.getAttribute("data-wbs-chart-field"),
        reported: line.getAttribute("data-wbs-chart-size") ?? "",
        layoutWidth: Math.round(line.getBoundingClientRect().width),
        layoutHeight: Math.round(line.getBoundingClientRect().height),
      })),
      total: Number(node.getAttribute("data-wbs-chart-total") ?? -1),
      boxWidth: Number(node.getAttribute("data-wbs-chart-width") ?? -1),
      cssWidth: node.getAttribute("style") ?? "",
      boxLayoutWidth: Math.round(node.getBoundingClientRect().width),
      // Help's Width is the width of the data element (pages.txt:29789), so the room the box gives its
      // content - not the border it draws around that content - is what has to equal the widest
      // element. clientWidth carries the padding, hence the subtraction.
      contentWidth: Math.round(
        node.clientWidth
        - Number.parseFloat(getComputedStyle(node).paddingLeft || 0)
        - Number.parseFloat(getComputedStyle(node).paddingRight || 0),
      ),
      boxSizing: getComputedStyle(node).boxSizing,
    };
  })()`);
}

/**
 * The WBS window's Chart view is per-container client state (workspace-view.ts's wbsViewByContainer
 * map), so a re-render can legitimately fall back to the table. Every scenario that has to read the
 * painted box drives the real toggle back to Chart first, and says so in its record.
 */
async function ensureChartView(page) {
  const before = await page.evaluate(`(() => ({
    window: Boolean(document.querySelector(".cp-wbs-window")),
    chart: Boolean(document.querySelector(".cp-wbs-window [data-wbs-chart]")),
    toggle: Boolean(document.querySelector('.cp-wbs-window [data-wbs-view="chart"]')),
  }))()`);
  if (!before.window) {
    const clicked = await page.evaluate(`(() => {
      const buttons = [...document.querySelectorAll('[data-menu="wbs"]')];
      const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(clicked, "the WBS navigation control is missing from the shell");
    await page.waitForSelector(".cp-wbs-window", "WBS window", 20000);
  }
  let switched = false;
  if (!before.chart) {
    const toggled = await page.evaluate(`(() => {
      const button = document.querySelector('.cp-wbs-window [data-wbs-view="chart"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(toggled, "the WBS window has no Chart View toggle");
    switched = true;
  }
  await page.waitForSelector(".cp-wbs-window [data-wbs-chart] .cp-wbs-chart-node", "painted chart box", 20000);
  await sleep(250);
  return { ...before, switched };
}

async function closeDialog(page) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const open = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(DIALOG)});
      return Boolean(dialog && dialog.open);
    })()`);
    if (!open) {
      await sleep(200);
      const again = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(DIALOG)});
        return Boolean(dialog && dialog.open);
      })()`);
      if (!again) return true;
      continue;
    }
    await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(DIALOG)});
      if (!dialog) return;
      const cancel = dialog.querySelector("[data-dialog-cancel]");
      if (cancel) cancel.click();
      else dialog.close();
    })()`);
    await sleep(200);
  }
  return false;
}

/** Open the dialog the way a user does - View menu, then the row - after settling leftovers. */
async function openDialogByMenu(page) {
  if ((await dialogState(page)).open) assert(await closeDialog(page), "the dialog left open by the previous scenario would not close");
  await ensureChartView(page);
  await openViewMenu(page);
  const model = await viewRowModel(page);
  assert(model, "the View menu has no Chart Box Template row");
  assert(!model.disabled, "the Chart Box Template row is disabled");
  const clicked = await page.evaluate(`(() => {
    const row = document.querySelector('[data-desktop-item="view.chart-box"]');
    if (!row) return "missing";
    row.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `View row click: ${clicked}`);
  await page.waitForSelector(`${DIALOG}[open]`, "chart-box-template dialog raised from the View menu", 15000);
  await sleep(350);
  return dialogState(page);
}

/** The same surface raised by Help's chord: Alt+V opens View, X runs the row. */
async function openDialogByChord(page) {
  if ((await dialogState(page)).open) assert(await closeDialog(page), "the dialog left open by the previous scenario would not close");
  await ensureChartView(page);
  await focusShellMenu(page, "view");
  await pressKey(page, KEY.altV);
  const menuUp = await page.evaluate(`(() => {
    const popup = document.querySelector('[data-desktop-popup="view"]');
    return Boolean(popup) && popup.getClientRects().length > 0;
  })()`);
  assert(menuUp, "Alt+V did not open the View menu");
  const before = writes();
  await pressKey(page, KEY.x);
  await page.waitForSelector(`${DIALOG}[open]`, "chart-box-template dialog raised by Alt-V, X", 15000);
  await sleep(350);
  return { state: await dialogState(page), writesBeforeOpen: before };
}

/**
 * Wrap the dialog primitives on the page so a dialog that vanishes can be pinned to whoever did it.
 * The shell re-renders on every write, which replaces the dialog node, and the reopen is a separate
 * call from the render; without this the witness can only report "it is not open" and not which of
 * close(), cancel or a skipped showModal() on a detached node left it that way.
 */
async function installDialogTrace(page) {
  return page.evaluate(`(() => {
    if (window.__cb22Trace) return "already";
    const trace = window.__cb22Trace = { showModal: [], close: [], cancel: [] };
    for (const method of ["showModal", "close"]) {
      const original = HTMLDialogElement.prototype[method];
      HTMLDialogElement.prototype[method] = function (...args) {
        trace[method].push({ dialog: this.dataset?.desktopDialog ?? null, inDocument: document.contains(this), wasOpen: this.open, at: Date.now() });
        return original.apply(this, args);
      };
    }
    document.addEventListener("cancel", (event) => trace.cancel.push({ dialog: event.target?.dataset?.desktopDialog ?? null }), true);
    return "installed";
  })()`);
}

async function dialogTrace(page) {
  return page.evaluate(`(() => {
    const trace = window.__cb22Trace;
    if (!trace) return null;
    const tail = (list) => (list || []).slice(-6);
    return { showModal: tail(trace.showModal), close: tail(trace.close), cancel: tail(trace.cancel), dialogs: [...document.querySelectorAll("dialog")].map((item) => [item.dataset?.desktopDialog ?? "?", item.open]) };
  })()`);
}

/** Press one of the dialog's list actions, which keeps the dialog open and re-renders it. */
async function applyAction(page, value) {
  const before = writes();
  const revisionBefore = await settledRevision(page);
  const atBaseline = Date.now();
  await installDialogTrace(page);
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(DIALOG)} + ' [name="chartBoxAction"][value="${value}"]');
    if (!button) return "missing";
    if (button.disabled) return "disabled";
    button.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `apply ${value}: ${clicked}`);
  const atClick = Date.now();
  await page.waitFor(
    `Boolean(document.querySelector(${JSON.stringify(DIALOG)})?.open)`,
    `chart-box-template dialog to be open again after ${value}`,
    15000,
  ).catch(async (error) => {
    throw new Error(`${error.message} :: trace ${JSON.stringify(await dialogTrace(page))}`);
  });
  await sleep(500);
  const settled = await settleWrites(page, { since: before });
  // One click of one of Help's six controls is one accepted write. The stored revision, not the request
  // counter, is what says so: this page's writes sit 1.4-2.1 s in flight, and a network event recorded
  // that late can fall outside the settle window and read as no write at all (which is what run T did).
  // The layout route moves exactly once per accepted publish whatever the event stream does, and a
  // publish refused for a duplicate revision is caught by apiFailures rather than here.
  const revisionAfter = await settledRevision(page);
  assert(revisionAfter - revisionBefore === 1, `apply ${value} moved the stored layout revision ${revisionBefore} -> ${revisionAfter}, not the one accepted publish a click owes (${settled.issued} write(s) recorded ${atClick - atBaseline} ms after the baseline, ${settled.total} total)`);
  return {
    writesBefore: before, writesAfter: settled.total, issued: settled.issued,
    revisionBefore, revisionAfter, clickAfterBaselineMs: atClick - atBaseline,
  };
}

/** Submit through OK, which applies the patch and closes the dialog. */
async function submitDialog(page) {
  const before = writes();
  const revisionBefore = await settledRevision(page);
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(DIALOG)} + " [data-dialog-ok]");
    if (!button) return "missing";
    button.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `OK submit: ${clicked}`);
  for (let attempt = 0; attempt < 40 && (await dialogState(page)).open; attempt += 1) await sleep(150);
  await sleep(700);
  const settled = await settleWrites(page, { since: before });
  // The same rule as the six controls, on the same measure: pressing OK applies the dialog once, which
  // is the stored revision moving by exactly one.
  const revisionAfter = await settledRevision(page);
  assert(revisionAfter - revisionBefore === 1, `OK moved the stored layout revision ${revisionBefore} -> ${revisionAfter}, not the one accepted publish a submit owes (${settled.issued} write(s) recorded, ${settled.total} total)`);
  return {
    writesBefore: before, writesAfter: settled.total, issued: settled.issued,
    revisionBefore, revisionAfter,
  };
}

async function setFieldInput(page, kind, field, value) {
  const attr = kind === "width" ? "data-chart-box-width" : "data-chart-box-height";
  const result = await page.evaluate(`(() => {
    const row = document.querySelector(${JSON.stringify(DIALOG)} + ' [data-chart-box-row="${field}"]');
    if (!row) return "row missing";
    const input = row.querySelector("[${attr}]");
    if (!input) return "input missing";
    input.value = ${JSON.stringify(String(value))};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return input.value;
  })()`);
  assert(result === String(value), `setting ${kind} on ${field}: ${result}`);
  await sleep(120);
}

/** The stored size map as [field, "WxH"] pairs, which is how every size claim in the notes reads. */
function sizeMapOf(sizes) {
  return Object.entries(sizes ?? {}).map(([field, size]) => [field, `${size.width}x${size.height}`]);
}

/**
 * The grid exactly as the submit will see it: every row's rendered value attribute beside its live
 * property, plus the entries FormData hands the shell. A size claim that reaches the server has to
 * survive this much, so a run that stores the wrong number can be pinned to the row whose property
 * left its attribute, or to a field list that no longer zips with its width list, rather than to a
 * theory about which render pass did it.
 */
async function formSnapshot(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return { present: false };
    const rows = [...dialog.querySelectorAll("[data-chart-box-row]")].map((row) => {
      const width = row.querySelector("[data-chart-box-width]");
      const height = row.querySelector("[data-chart-box-height]");
      return [
        row.getAttribute("data-chart-box-row"),
        (width?.getAttribute("value") ?? "?") + "x" + (height?.getAttribute("value") ?? "?"),
        (width?.value ?? "?") + "x" + (height?.value ?? "?"),
      ];
    });
    const form = dialog.querySelector("form") ?? dialog;
    const entries = [...new FormData(form).entries()];
    const picked = (name) => entries.filter((entry) => entry[0] === name).map((entry) => entry[1]);
    const trace = window.__cb22Trace;
    let local = null;
    try {
      const raw = window.localStorage.getItem("cubi:workspace-visual-preferences");
      local = raw ? (JSON.parse(raw)?.presentation?.wbs?.chartBoxSizes ?? null) : null;
    } catch {
      local = "unreadable";
    }
    return {
      present: true,
      open: dialog.open,
      rows,
      sample: [...dialog.querySelectorAll("[data-chart-box-sample-line]")].map((line) => [line.getAttribute("data-chart-box-sample-line"), line.getAttribute("style")]),
      local,
      fields: picked("chartBoxField"),
      // The numbers a submit carries are read off the controls themselves, and the control names are
      // reported beside them: a Width group that shares one name is what lets the browser spread a
      // single value over every row, so the names belong in the evidence rather than in a guess.
      widthNames: [...dialog.querySelectorAll("[data-chart-box-width]")].map((input) => input.name),
      heightNames: [...dialog.querySelectorAll("[data-chart-box-height]")].map((input) => input.name),
      widths: rows.map((row) => row[2].split("x")[0]),
      heights: rows.map((row) => row[2].split("x")[1]),
      postedWidths: picked("chartBoxWidth"),
      selected: picked("chartBoxSelected"),
      actions: picked("chartBoxAction"),
      total: dialog.querySelector("[data-chart-box-total]")?.getAttribute("data-chart-box-total") ?? null,
      dialogs: document.querySelectorAll(${JSON.stringify(DIALOG)}).length,
      trace: trace ? { showModal: trace.showModal.length, close: trace.close.length, cancel: trace.cancel.length } : null,
    };
  })()`);
}

async function selectRow(page, field) {
  const result = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(DIALOG)} + ' input[name="chartBoxSelected"][value="${field}"]');
    if (!input) return "missing";
    if (input.disabled) return "disabled";
    input.click();
    return input.checked ? "checked" : "click did not check it";
  })()`);
  assert(result === "checked", `selecting ${field}: ${result}`);
  await sleep(120);
}

/**
 * The layout as the server stores it, read over HTTP at a route this session touched.
 *
 * `commitLayout` posts `{revision, columns, metadata}` and the answer is the stored definition, so
 * this is the only place a persistence claim can be checked without trusting the page's memory. The
 * session touches several layout routes (catalogue, per-scope definition, revision history), so each
 * candidate is read newest-first and the one that actually carries the chart box wins; the paths that
 * were tried go into the artifact.
 *
 * A box the user never applied is legitimately absent - Help's template then comes from the product's
 * defaults rather than from storage - so an absent box answers `null` and carries the stored
 * presentation's own keys for the record. Callers that need a stored box say so.
 */
async function storedLayout(page) {
  const candidates = [...new Set(
    layoutUrls()
      .map((url) => url.replace(baseUrl, ""))
      .filter((path) => path.includes("/p6/layouts/"))
      .filter((path) => !/\/(revisions|default)$/.test(path)),
  )].reverse();
  assert(candidates.length, `the session never touched a layout definition route: ${JSON.stringify(layoutUrls().slice(-4))}`);
  const read = await page.evaluate(`(async () => {
    const tried = [];
    for (const path of ${JSON.stringify(candidates)}) {
      const response = await fetch(path, { credentials: "same-origin" });
      const body = await response.json().catch(() => null);
      const layout = body?.layout ?? body;
      const presentation = layout?.metadata?.presentation ?? null;
      const wbs = presentation?.wbs ?? null;
      tried.push({
        path,
        status: response.status,
        hasBox: Array.isArray(wbs?.chartBoxTemplate),
        presentationKeys: presentation ? Object.keys(presentation).sort() : [],
        wbsKeys: wbs ? Object.keys(wbs).sort() : [],
        revision: layout?.revision ?? null,
      });
      if (Array.isArray(wbs?.chartBoxTemplate)) {
        return { found: { path, status: response.status, revision: layout?.revision ?? null, template: wbs.chartBoxTemplate, sizes: wbs.chartBoxSizes ?? null }, tried };
      }
    }
    return { found: null, tried };
  })()`, { awaitPromise: true });
  if (!read.found) {
    lastStoredTried = read.tried;
    return null;
  }
  lastStoredTried = read.tried;
  read.found.tried = read.tried;
  return read.found;
}

/** Scenarios that have applied something need a stored box; say which routes were checked if not. */
function needStored(value, claim) {
  assert(value, `${claim}: no layout definition this session touched carried a chart box (tried ${JSON.stringify(lastStoredTried)})`);
  return value;
}

async function enterProject(page) {
  const mounted = await page.evaluate(`(() => {
    const tabs = [...document.querySelectorAll(".cp-project-tabs [data-project-tab]")];
    return tabs.some((tab) => tab.getAttribute("data-project-tab") === ${JSON.stringify(PROJECT)});
  })()`);
  if (mounted) {
    await ensureChartView(page);
    return { reentered: false };
  }
  // A reload lands on the launcher while its project cards are still being fetched, so the card is
  // waited for rather than assumed missing: an absent card here is a shell state, not a product claim.
  await page.waitFor(
    `Boolean(document.querySelector('[data-project-id=${JSON.stringify(PROJECT)}]') || document.querySelector('.cp-project-tabs [data-project-tab=${JSON.stringify(PROJECT)}]'))`,
    `${PROJECT} to appear in the launcher or the tab strip`,
    20000,
  ).catch(() => undefined);
  const picker = await page.evaluate(`(() => {
    const card = document.querySelector('[data-project-id=${JSON.stringify(PROJECT)}]');
    if (!card) return false;
    card.click();
    return true;
  })()`);
  assert(picker, `the launcher offers no ${PROJECT} card to re-enter the shell`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after re-entry", 40000);
  await sleep(1200);
  const opened = await ensureChartView(page);
  reentryLog.push(opened);
  return { reentered: true, opened };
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
    if (url.includes(LAYOUT_PATH_FRAGMENT)) {
      const posted = (() => {
        try {
          return JSON.parse(params.request.postData ?? "{}");
        } catch {
          return null;
        }
      })();
      const frames = (params.initiator?.stack?.callFrames ?? []).filter((frame) => String(frame.url).includes("/dist/"));
      const shortName = (frame) => String(frame.url).replace(baseUrl, "").replace(/^\/?dist\//, "");
      const caller = frames.slice(0, 4).map((frame) => frame.functionName || `line ${frame.lineNumber}`).join(" < ");
      // Whichever layout value a POST carried, so a rejected write can be matched to the UI action that
      // asked for it instead of being guessed at from the interval between the two calls.
      const box = posted?.metadata?.presentation?.wbs ?? {};
      const signature = {
        template: Array.isArray(box.chartBoxTemplate) ? box.chartBoxTemplate.join(",") : null,
        sizes: Object.keys(box.chartBoxSizes ?? {}).length,
        columns: Array.isArray(posted?.columns) ? posted.columns.length : null,
      };
      const entry = {
        kind: "request",
        method: params.request.method,
        url: url.replace(baseUrl, ""),
        at: Date.now(),
        requestId: params.requestId,
        scenario: currentScenario,
      };
      if (params.request.method === "POST") {
        entry.revision = posted?.revision ?? null;
        entry.signature = `${signature.template}/${signature.sizes} sizes/${signature.columns} cols`;
      }
      if (caller) entry.initiatedBy = caller;
      // Two writes that carry the same revision can only be told apart by the code that issued them, and
      // the four names alone collapsed both of them to "request < post < save < save".
      if (frames.length) entry.stack = frames.slice(0, 8).map((frame) => `${frame.functionName || "anonymous"} @ ${shortName(frame)}:${frame.lineNumber}:${frame.columnNumber}`);
      apiCalls.push(entry);
      if (params.request.method === "POST") layoutWrites.push({ ...entry });
    }
    if (url.includes("/api/") && params.response?.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes(LAYOUT_PATH_FRAGMENT)) {
      apiCalls.push({ kind: "response", status: params.response.status, url: url.replace(baseUrl, ""), requestId: params.requestId, at: Date.now() });
      // A 409 on a layout POST is a save the server refused, whatever the page went on to display.
      // Counting only 5xx here let a rejected write pass as a clean run, so the row that issued it is
      // recorded beside the call stack the browser saw.
      if (params.response.status >= 400) {
        const write = layoutWrites.find((entry) => entry.requestId === params.requestId);
        const failure = {
          status: params.response.status,
          url: url.replace(baseUrl, ""),
          kind: write ? "layout-write-rejected" : "layout-request-failed",
          ...(write ? { revision: write.revision, scenario: write.scenario, initiatedBy: write.initiatedBy, signature: write.signature } : {}),
        };
        apiFailures.push(failure);
        // REVISION_CONFLICT and IMMUTABLE_LAYOUT_REVISION call for different fixes, and the page renders
        // the same notice for both, so the refused body is read out of the network log itself.
        void page.cdp
          .send("Network.getResponseBody", { requestId: params.requestId })
          .then((body) => { failure.body = String(body?.body ?? "").slice(0, 300); })
          .catch(() => { failure.body = null; });
      }
    }
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Page.javascriptDialogOpening", (params) => {
    confirmPrompts.push({ at: new Date().toISOString(), type: params.type, message: String(params.message ?? "").slice(0, 240) });
    page.cdp.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => undefined);
  });

  const report = {
    contract: "cubi-chart-box-template.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    project: PROJECT,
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
    cleanup,
  };

  function writeReport() {
    report.scenarios = scenarios;
    report.layoutWrites = writeLedger();
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "chart-box-v26.json"), JSON.stringify(report, null, 2));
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
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 40000);
    await sleep(1500);
    await setLanguage(page, "en");
    const entry = await ensureChartView(page);

    const baseline = await paintedBox(page);
    const stored = await storedLayout(page);
    report.baseline = { entry, painted: baseline, stored, storedTried: stored?.tried ?? null };
    assert(baseline.mounted && !baseline.empty, `the WBS chart painted no chart box: ${JSON.stringify(baseline)}`);
    assert(baseline.order.length, `the painted box carries no elements: ${JSON.stringify(baseline)}`);

    // Every size claim in this run is a per-element claim, and a layout whose rows all carry the same
    // size - or that has been driven down to one element by an earlier run - cannot show a flattening
    // or a reordering defect at all. S5 also types the dialog's own boundary 400x60 on the first row, so
    // a box that already holds that pair would score a change the user never caused. The run therefore
    // starts from the product's documented defaults and types away from them. Setup is allowed to work
    // around a dialog the shell drops (it reopens through the menu) and records what it had to do; the
    // scored Add/Delete claims in S6 are held to the stricter rule.
    const DEFAULT_SIZES = {
      // apps/web/src/workspace-presentation.ts DEFAULT_CHART_BOX_SIZES.
      code: [92, 14], name: [184, 16], activities: [104, 14], sequence: [80, 14], revision: [72, 14],
    };
    const prime = await openDialogByMenu(page);
    const offDefaults = (rows) =>
      rows.length !== Object.keys(DEFAULT_SIZES).length
      || new Set(rows.map((row) => `${row.width}x${row.height}`)).size < rows.length
      || rows.some((row) => Number(row.width) !== DEFAULT_SIZES[row.field]?.[0] || Number(row.height) !== DEFAULT_SIZES[row.field]?.[1]);
    if (offDefaults(prime.rows)) {
      const asFound = { rows: prime.rows.map((row) => [row.field, row.width, row.height]), stored: stored?.sizes ?? null };
      const setup = { adds: [], reopens: 0 };
      for (let round = 0; round < Object.keys(DEFAULT_SIZES).length; round += 1) {
        let current = await dialogState(page);
        if (!current.open) {
          current = await openDialogByMenu(page);
          setup.reopens += 1;
        }
        const option = current.addOptions[0];
        if (!option) break;
        await page.evaluate(`(() => {
          const select = document.querySelector(${JSON.stringify(DIALOG)} + " [data-chart-box-add-field]");
          select.value = ${JSON.stringify(option)};
          select.dispatchEvent(new Event("change", { bubbles: true }));
        })()`);
        const step = await applyAction(page, "add").catch((error) => ({ error: String(error && error.message ? error.message : error) }));
        setup.adds.push([option, step?.error ? "left the dialog" : "ok"]);
      }
      const shown = await dialogState(page);
      await installDialogTrace(page);
      const trail = [];
      for (const row of shown.rows) {
        const want = DEFAULT_SIZES[row.field];
        assert(want, `the dialog offers an element with no documented default size: ${row.field}`);
        await setFieldInput(page, "width", row.field, want[0]);
        await setFieldInput(page, "height", row.field, want[1]);
        // Read the whole grid back after every row, not just the one typed: the claim this run has to
        // make is that five same-named Width controls can hold five different numbers at once.
        const after = await formSnapshot(page);
        trail.push([row.field, (after.rows ?? []).map(([field, , held]) => `${field}=${held}`).join(" "), after.total, after.dialogs]);
      }
      const atSubmit = await formSnapshot(page);
      const primed = await submitDialog(page);
      const paintedPrime = await ensureChartView(page).then(() => paintedBox(page));
      const storedPrime = needStored(await storedLayout(page), "the priming submit stored nothing");
      const wrong = shown.rows.filter((row) => {
        const kept = storedPrime.sizes?.[row.field];
        return kept?.width !== DEFAULT_SIZES[row.field][0] || kept?.height !== DEFAULT_SIZES[row.field][1];
      });
      report.baseline.asFound = asFound;
      report.baseline.primed = {
        writes: [primed.writesBefore, primed.writesAfter], revision: storedPrime.revision, sizes: storedPrime.sizes,
        setup, trail, atSubmit, afterSubmit: await formSnapshot(page), trace: await dialogTrace(page),
      };
      report.baseline.painted = paintedPrime;
      report.baseline.stored = storedPrime;
      assert(!wrong.length, `priming stored the wrong size for ${wrong.map((row) => `${row.field}: wanted ${DEFAULT_SIZES[row.field][0]}x${DEFAULT_SIZES[row.field][1]}, stored ${JSON.stringify(storedPrime.sizes?.[row.field])}`).join("; ")}`
        + ` | typed trail ${JSON.stringify(trail)}`
        + ` | grid at OK ${JSON.stringify(atSubmit.rows)} fields ${JSON.stringify(atSubmit.fields)} widths ${JSON.stringify(atSubmit.widths)} heights ${JSON.stringify(atSubmit.heights)} selected ${JSON.stringify(atSubmit.selected)} actions ${JSON.stringify(atSubmit.actions)}`
        + ` | stored ${JSON.stringify(sizeMapOf(storedPrime.sizes))} revision ${storedPrime.revision}`
        + ` | trace ${JSON.stringify(report.baseline.primed.trace)}`);
      log(`  primed ${shown.rows.length} elements at distinct sizes, setup ${JSON.stringify(setup)}`);
    }

    recover = async () => {
      if ((await dialogState(page)).open) await closeDialog(page);
      await ensureChartView(page).catch(() => {});
    };

    await scenario("S1", "View carries Chart Box Template on X and the row opens Help's six controls", async () => {
      await openViewMenu(page);
      const model = await viewRowModel(page);
      assert(model, "the View menu has no Chart Box Template row");
      assert(model.access === "x", `row access key is ${JSON.stringify(model.access)}, Help's chord is Alt-V, X`);
      assert(model.command === "dialog.chart-box-template", `row command is ${JSON.stringify(model.command)}`);
      assert(model.icon === "chartBox", `row glyph is ${JSON.stringify(model.icon)}`);
      assert(/Chart Box Template/.test(model.label), `row label is ${JSON.stringify(model.label)}`);
      assert(model.visible, "the View row is not rendered");
      assert(!model.disabled, "the View row is disabled");
      assert(model.position > model.afterFontRow, `Help puts the row after the table-font rows: ${model.position} vs ${model.afterFontRow}`);
      const state = await openDialogByMenu(page);
      assert(state.title === "Chart Box Template", `dialog title is ${JSON.stringify(state.title)}`);
      assert(JSON.stringify(state.headers) === JSON.stringify(["Field Name", "Width", "Height", "Selected"]), `grid headers: ${JSON.stringify(state.headers)}`);
      assert(state.legends.includes("Sample Box"), `fieldsets: ${JSON.stringify(state.legends)}`);
      assert(state.add.present && state.delete.present && state.shiftUp.present && state.shiftDown.present, "a list action is missing");
      assert(/Total Width/.test(state.totalLabel), `tfoot label is ${JSON.stringify(state.totalLabel)}`);
      await capture(page, "s1-dialog");
      await closeDialog(page);
      return { model, rows: state.rows.length, headers: state.headers, legends: state.legends };
    });

    await scenario("S2", "Alt-V, X reaches the same dialog through real key events", async () => {
      const { state, writesBeforeOpen } = await openDialogByChord(page);
      assert(state.open, "the chord did not leave the dialog open");
      assert(state.title === "Chart Box Template", `chord dialog title is ${JSON.stringify(state.title)}`);
      // The chord must raise the box the chart is actually painting, whether that box came from
      // storage or from the product's defaults - either way it is the same effective template.
      const effective = report.baseline.stored?.template ?? report.baseline.painted.order;
      assert(JSON.stringify(state.rows.map((row) => row.field)) === JSON.stringify(effective), `the chord raised ${JSON.stringify(state.rows.map((row) => row.field))}, the effective box is ${JSON.stringify(effective)}`);
      assert(writesBeforeOpen === writes(), `opening the dialog wrote to the layout route (${writesBeforeOpen} -> ${writes()})`);
      await capture(page, "s2-chord");
      await closeDialog(page);
      return { rows: state.rows.length, fields: state.rows.map((row) => row.field), writes: writesBeforeOpen };
    });

    await scenario("S3", "Grid, sample box and painted chart agree on order, sizes and Total Width", async () => {
      const state = await openDialogByMenu(page);
      const painted = await paintedBox(page);
      assert(JSON.stringify(state.rows.map((row) => row.field)) === JSON.stringify(state.sampleOrder), `sample order drifts from the grid: ${JSON.stringify(state.sampleOrder)} vs ${JSON.stringify(state.rows.map((row) => row.field))}`);
      assert(JSON.stringify(state.sampleOrder) === JSON.stringify(painted.order), `painted order drifts from the sample: ${JSON.stringify(painted.order)} vs ${JSON.stringify(state.sampleOrder)}`);
      const sum = state.rows.reduce((total, row) => total + row.width, 0);
      // Whether the grid disagrees with its own Total Width in the rendered attribute or only in the
      // live property says who is wrong: a value="" attribute that already reads one number is the
      // shell rendering a flat presentation, while a correct attribute beside a different property
      // means the inputs were rewritten after the render - and a submit posts the property, not the
      // attribute, so the flat numbers would be what reaches storage.
      note("grid at open", {
        total: state.total,
        sum,
        rows: state.rows.map((row) => [row.field, `attr ${row.widthAttr}x${row.heightAttr}`, `prop ${row.width}x${row.height}`]),
        dialogs: state.dialogs,
        sample: state.sampleStyles,
        painted: painted.sizes.map((line) => [line.field, line.reported]),
      });
      assert(state.total === sum, `Total Width reads ${state.total}, the Width column sums to ${sum}`);
      assert(state.totalText === `${sum} px`, `Total Width text is ${JSON.stringify(state.totalText)}`);
      assert(state.sampleTotal === sum, "the sample box reports a different total");
      const widest = Math.max(...state.rows.map((row) => row.width));
      assert(painted.boxWidth === widest, `the painted box claims width ${painted.boxWidth}, the widest element is ${widest}`);
      assert(painted.total === sum, `the painted node reports total ${painted.total}, the widths sum to ${sum}`);
      for (const row of state.rows) {
        const line = painted.sizes.find((item) => item.field === row.field);
        assert(line, `${row.field} is in the dialog but not on the painted box`);
        assert(line.reported === `${row.width}x${row.height}`, `${row.field} paints ${line.reported}, the dialog says ${row.width}x${row.height}`);
        assert(Math.abs(line.layoutWidth - row.width) <= 1, `${row.field} lays out at ${line.layoutWidth}px against a declared ${row.width}px`);
      }
      // Help gives each element its own Width (:29789) and reports Total Width as the sum of them
      // (:29791); that the box itself takes the width of its widest element is CUBI's own rendering
      // rule, stated on the dialog's note at workspace-dialogs.ts:2378 rather than quoted from Help.
      // Either way the room the box leaves for its content has to be exactly that figure - the
      // measurement a border-box node would fail by its own padding and border.
      assert(Math.abs(painted.contentWidth - widest) <= 1, `the painted box gives its content ${painted.contentWidth}px, the widest element is ${widest}px (box-sizing ${painted.boxSizing})`);
      // Help's limits are the inputs' own, so a user cannot type past what the product accepts.
      for (const row of state.rows) {
        assert(row.widthLimits.min === 40 && row.widthLimits.max === 400, `${row.field} width input carries ${JSON.stringify(row.widthLimits)}`);
        assert(row.heightLimits.min === 10 && row.heightLimits.max === 60, `${row.field} height input carries ${JSON.stringify(row.heightLimits)}`);
      }
      await capture(page, "s3-agreement");
      await closeDialog(page);
      return { order: state.rows.map((row) => row.field), total: state.total, widest, painted: painted.sizes, contentWidth: painted.contentWidth, boxLayoutWidth: painted.boxLayoutWidth, boxSizing: painted.boxSizing };
    });

    await scenario("S4", "Shift Down moves the selected element and both the paint and the server follow", async () => {
      const state = await openDialogByMenu(page);
      assert(state.rows.length >= 2, `the box holds ${state.rows.length} elements, order cannot move`);
      const from = state.rows.map((row) => row.field);
      const moved = from[1];
      const before = await storedLayout(page);
      await selectRow(page, moved);
      const applied = await applyAction(page, "shift-down");
      const after = await dialogState(page);
      const want = [...from];
      want.splice(1, 1);
      want.splice(2, 0, moved);
      assert(JSON.stringify(after.rows.map((row) => row.field)) === JSON.stringify(want), `grid after Shift Down: ${JSON.stringify(after.rows.map((row) => row.field))}, expected ${JSON.stringify(want)}`);
      assert(after.rows.find((row) => row.checked)?.field === from[0], `the selection jumped: ${JSON.stringify(after.rows.map((row) => [row.field, row.checked]))}`);
      const painted = await ensureChartView(page).then(() => paintedBox(page));
      assert(JSON.stringify(painted.order) === JSON.stringify(want), `the painted box is ${JSON.stringify(painted.order)}, the dialog says ${JSON.stringify(want)}`);
      const stored = needStored(await storedLayout(page), "Shift Down never stored a chart box");
      assert(JSON.stringify(stored.template) === JSON.stringify(want), `the server stored ${JSON.stringify(stored.template)}`);
      assert(stored.revision > (before?.revision ?? 0), `the layout revision stayed ${stored.revision} (was ${before?.revision ?? "unset"})`);
      // A reorder must not disturb the per-element sizes: the grid re-rendered after the write has to
      // still show each element's own stored size, not one value shared by the whole list. The
      // rendered attribute is read beside the live property because those two disagreeing is itself
      // the finding - it says the markup was written from one map and the control kept another.
      const shifted = await formSnapshot(page);
      // A second read once the page has settled: a control whose value moves after the render is
      // being written by the browser rather than by the markup, and only a delayed read can tell.
      const settled = await sleep(1500).then(() => formSnapshot(page));
      note("shell vs server after Shift Down", { grid: shifted.rows, sample: shifted.sample, total: shifted.total, posts: { fields: shifted.fields, widths: shifted.widths, heights: shifted.heights }, local: shifted.local, trace: shifted.trace, server: stored.sizes, settledGrid: settled.rows, settledTotal: settled.total, settledNames: settled.widthNames, settledSample: settled.sample, settledPosts: { widths: settled.widths, heights: settled.heights } });
      for (const row of after.rows) {
        const want = stored.sizes?.[row.field];
        assert(
          want && row.width === want.width && row.height === want.height,
          `Shift Down left ${row.field} showing ${row.width}x${row.height} (its markup says ${row.widthAttr}x${row.heightAttr}) while the server holds ${JSON.stringify(want)}`
          + ` | grid ${JSON.stringify(shifted.rows)} | total ${shifted.total} | sample ${JSON.stringify(shifted.sample)}`
          + ` | posts fields ${JSON.stringify(shifted.fields)} widths ${JSON.stringify(shifted.widths)} heights ${JSON.stringify(shifted.heights)}`
          + ` | local ${JSON.stringify(shifted.local)} | trace ${JSON.stringify(shifted.trace)}`,
        );
      }
      // The settled grid is the one a user reads and the one the next Apply posts, so the reorder has
      // to survive to that point rather than to the first frame after the render. A value that differs
      // from what the markup declared was written by the browser after the render, not by the product.
      assert(settled.present && (settled.rows ?? []).length, `the grid vanished before it settled: ${JSON.stringify(settled)}`);
      for (const [field, declared, shown] of settled.rows) {
        const want = stored.sizes?.[field];
        assert(want && shown === `${want.width}x${want.height}`, `Shift Down left ${field} settled at ${shown} (markup declares ${declared}) while the server holds ${JSON.stringify(want)}`
          + ` | settled ${JSON.stringify(settled.rows)} | posts widths ${JSON.stringify(settled.widths)} for fields ${JSON.stringify(settled.fields)}`
          + ` | control names ${JSON.stringify(settled.widthNames)} | total ${settled.total} | sample ${JSON.stringify(settled.sample)}`);
        assert(declared === shown, `${field} settles at ${shown} but the render declared ${declared}: a control was rewritten after the markup was written`);
      }
      const settledWidths = settled.rows.map(([field]) => String(stored.sizes?.[field]?.width));
      assert(JSON.stringify(settled.widths) === JSON.stringify(settledWidths), `the settled Width controls hold ${JSON.stringify(settled.widths)}, the stored per-element sizes are ${JSON.stringify(settledWidths)}`);
      assert(!(settled.postedWidths ?? []).length, `the dialog renders its Width controls under one shared name (${JSON.stringify(settled.widthNames)}), which is how one remembered value reaches every row`);
      await capture(page, "s4-shift-down");
      await closeDialog(page);
      return { from, to: want, moved, revision: [before?.revision ?? null, stored.revision], writes: [applied.writesBefore, applied.writesAfter], publish: [applied.revisionBefore, applied.revisionAfter] };
    });

    await scenario("S5", "Width and Height typed on a row reach the painted box and the stored layout", async () => {
      const state = await openDialogByMenu(page);
      const field = state.rows[0].field;
      // Typing a pair the row already holds would prove nothing, so the boundary values have to be a
      // change from the state the run primed. This line is what keeps S5 from passing vacuously.
      assert(state.rows[0].width !== 400 || state.rows[0].height !== 60, `${field} already held the boundary 400x60 before S5 typed it: ${JSON.stringify(state.rows[0])}`);
      const before = await storedLayout(page);
      note("dialog rows", state.rows.map((row) => [row.field, `attr ${row.widthAttr}x${row.heightAttr}`, `prop ${row.width}x${row.height}`]));
      note("dialog render", { total: state.total, dialogs: state.dialogs, sample: state.sampleStyles });
      note("stored sizes", before?.sizes ?? null);
      // The chart paints from the same stored presentation, so a grid that disagrees with the paint
      // is a state problem in the shell rather than a value the server never got.
      note("painted at open", await paintedBox(page));
      // The boundary values the dialog's own inputs declare, so the run proves the limits are wired
      // without asking a number field to submit a value it is configured to reject.
      await setFieldInput(page, "width", field, 400);
      await setFieldInput(page, "height", field, 60);
      // What the page is about to send, read the way the shell reads it. The last run's stored sizes
      // collapsed rows nobody edited, and only this line can say whether the DOM or the patch did it.
      note("form at submit", await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(DIALOG)});
        if (!dialog) return "no dialog";
        const form = dialog.querySelector("form") ?? dialog;
        const data = new FormData(form);
        return {
          domFields: [...dialog.querySelectorAll("[name=chartBoxField]")].map((input) => input.value),
          domWidths: [...dialog.querySelectorAll("[data-chart-box-width]")].map((input) => [input.value, input.name, input.disabled]),
          domHeights: [...dialog.querySelectorAll("[data-chart-box-height]")].map((input) => [input.value, input.name, input.disabled]),
          formFields: data.getAll("chartBoxField").map(String),
          // Each row's own control read back out of the FormData the submit carries, so a value that
          // wandered to another row cannot hide inside a name-ordered list.
          formWidths: [...dialog.querySelectorAll("[data-chart-box-width]")].map((input) => String(data.get(input.name) ?? "")),
          formHeights: [...dialog.querySelectorAll("[data-chart-box-height]")].map((input) => String(data.get(input.name) ?? "")),
          formEntries: [...data.entries()].map(([key, value]) => [key, String(value)]).slice(0, 40),
        };
      })()`));
      const submitted = await submitDialog(page);
      assert(!(await dialogState(page)).open, "OK left the dialog open");
      const painted = await ensureChartView(page).then(() => paintedBox(page));
      const line = painted.sizes.find((item) => item.field === field);
      assert(line?.reported === "400x60", `${field} paints ${JSON.stringify(line?.reported)}`);
      assert(Math.abs(line.layoutHeight - 60) <= 1, `${field} lays out at ${line.layoutHeight}px tall against a declared 60px`);
      assert(painted.boxWidth === 400, `the box width reads ${painted.boxWidth}, the widest element is now 400`);
      assert(painted.total === state.total - state.rows[0].width + 400, `Total Width after the edit is ${painted.total}, expected ${state.total - state.rows[0].width + 400}`);
      const stored = needStored(await storedLayout(page), "the typed sizes never reached storage");
      assert(stored.sizes?.[field]?.width === 400, `the server kept width ${JSON.stringify(stored.sizes?.[field])}`);
      assert(stored.sizes?.[field]?.height === 60, `the server kept height ${JSON.stringify(stored.sizes?.[field])}`);
      await capture(page, "s5-sized");
      return { field, totalBefore: state.total, totalAfter: painted.total, revision: [before?.revision ?? null, stored.revision], writes: [submitted.writesBefore, submitted.writesAfter] };
    });

    await scenario("S6", "Add puts a type in the box, Delete takes it out, and a one-element box refuses to empty", async () => {
      const state = await openDialogByMenu(page);
      // The last run's real cause sat in report.consoleErrors, where nothing read it: the layout route
      // answered IMMUTABLE_LAYOUT_REVISION, a rejected save that leaves the shell on a stale revision
      // and the dialog never reopened. Name the page's own errors inside the scenario that saw them.
      note("page errors so far", consoleErrors.slice(-4));
      note("writes counted", writes());
      // The rendered grid is the shell's own presentation and the layout route is the server's. Read
      // both before touching anything: if they already disagree here, the collapse was introduced
      // above, and the numbers below have to be attributed to the right submit.
      const storedBeforeS6 = (await storedLayout(page))?.sizes ?? null;
      note("shell vs server at S6 open", {
        grid: state.rows.map((row) => [row.field, `attr ${row.widthAttr}x${row.heightAttr}`, `prop ${row.width}x${row.height}`]),
        server: Object.entries(storedBeforeS6 ?? {}).map(([field, size]) => [field, `${size.width}x${size.height}`]),
      });
      // When every information type is already in the box the palette is legitimately empty (Help's
      // Add has nothing left to offer), so the type this row re-adds is produced the way a user
      // produces it: Delete takes one out through the same control, and Add has to put it back.
      let grid = state;
      let missing = grid.addOptions[0] ?? null;
      let freed = null;
      if (!missing) {
        const victim = grid.rows[grid.rows.length - 1].field;
        await selectRow(page, victim);
        const freeWrite = await applyAction(page, "delete");
        const heldDelete = needStored(await storedLayout(page), "the freeing Delete left nothing stored");
        grid = await dialogState(page);
        note("freed a type with Delete", { victim, publish: [freeWrite.revisionBefore, freeWrite.revisionAfter], template: heldDelete.template, sizes: sizeMapOf(heldDelete.sizes), addOptions: grid.addOptions });
        assert(!heldDelete.template.includes(victim), `the server still holds ${victim}: ${JSON.stringify(heldDelete.template)}`);
        assert(grid.addOptions.includes(victim), `${victim} left the box but the palette never offered it again: ${JSON.stringify(grid.addOptions)}`);
        // An element the user never touched keeps its own size across a Delete of a different one -
        // in the layout, and in the grid as it stands once the re-render has settled, which is the
        // number the next Apply would post.
        const afterDelete = await sleep(1200).then(() => formSnapshot(page));
        note("grid after the freeing Delete", { rows: afterDelete.rows, widthNames: afterDelete.widthNames, total: afterDelete.total, sample: afterDelete.sample });
        assert(!(afterDelete.rows ?? []).some(([field]) => field === victim), `the grid still lists ${victim} after the Delete: ${JSON.stringify(afterDelete.rows)}`);
        for (const row of state.rows.filter((item) => item.field !== victim)) {
          const kept = heldDelete.sizes?.[row.field];
          assert(kept && kept.width === row.width && kept.height === row.height, `Delete of ${victim} moved ${row.field} from ${row.width}x${row.height} to ${JSON.stringify(kept)}`);
          const shown = (afterDelete.rows ?? []).find(([field]) => field === row.field);
          assert(shown && shown[2] === `${row.width}x${row.height}`, `Delete of ${victim} left ${row.field} showing ${shown?.[2]} while the server holds ${JSON.stringify(kept)}`
            + ` | settled ${JSON.stringify(afterDelete.rows)} | control names ${JSON.stringify(afterDelete.widthNames)} | total ${afterDelete.total}`);
        }
        missing = victim;
        freed = { victim, revision: heldDelete.revision };
      }
      assert(missing, "no information type is offered for Add, so the palette was never tested");
      const added = await page.evaluate(`(() => {
        const select = document.querySelector(${JSON.stringify(DIALOG)} + " [data-chart-box-add-field]");
        if (!select) return "missing";
        select.value = ${JSON.stringify(missing)};
        if (select.value !== ${JSON.stringify(missing)}) return "option refused";
        select.dispatchEvent(new Event("change", { bubbles: true }));
        return select.value;
      })()`);
      assert(added === missing, `choosing the information type: ${added}`);
      note("open after the type is chosen", { open: (await dialogState(page)).open, writes: writes() });
      const addWrite = await applyAction(page, "add").catch(async (error) => {
        // The last run timed out here with the dialog gone, and the write had still landed. What the
        // DOM looked like at that moment is the difference between a re-render that dropped the
        // reopen and a change handler that submitted the form without the Apply marker.
        const after = await dialogState(page);
        note("Add submit left", { open: after.open, present: after.present, dialogs: after.dialogs, rows: after.rows.map((row) => [row.field, `attr ${row.widthAttr}x${row.heightAttr}`, `prop ${row.width}x${row.height}`]), writesNow: writes() });
        throw error;
      });
      // Help gives every element its own Width and Height (pages.txt:29789-29790), so Add brings one
      // line in and changes none of the others: each element already in the box keeps the size the
      // server held for it and the new one arrives at its documented default. Read off the stored
      // layout right after the write, because that is the map the next dialog render is built from.
      const afterAdd = needStored(await storedLayout(page), "Add left nothing stored");
      const beforeSizes = Object.fromEntries(grid.rows.map((row) => [row.field, [row.width, row.height]]));
      note("sizes across the Add", { publish: [addWrite.revisionBefore, addWrite.revisionAfter], before: beforeSizes, after: sizeMapOf(afterAdd.sizes) });
      for (const [field, size] of Object.entries(beforeSizes)) {
        const kept = afterAdd.sizes?.[field];
        assert(kept && kept.width === size[0] && kept.height === size[1], `Add of ${missing} moved ${field} from ${size.join("x")} to ${JSON.stringify(kept)}`);
      }
      const newSize = afterAdd.sizes?.[missing];
      assert(`${newSize?.width}x${newSize?.height}` === DEFAULT_SIZES[missing].join("x"), `Add stored ${JSON.stringify(newSize)} for ${missing}, Help's default is ${DEFAULT_SIZES[missing].join("x")}`);
      const grown = await dialogState(page);
      assert(grown.rows.some((row) => row.field === missing), `Add did not put ${missing} in the grid: ${JSON.stringify(grown.rows.map((row) => row.field))}`);
      assert(grown.sampleOrder.includes(missing), "the sample box did not gain the type");
      // And the grid keeps those numbers once the re-render has settled: a Width group the browser can
      // rewrite is exactly what turns the next Apply into a flattened layout.
      const grownSettled = await sleep(1200).then(() => formSnapshot(page));
      note("grid settled after the Add", { rows: grownSettled.rows, widthNames: grownSettled.widthNames, total: grownSettled.total });
      for (const [field, declared, shown] of grownSettled.rows ?? []) {
        const want = afterAdd.sizes?.[field];
        assert(want && shown === `${want.width}x${want.height}`, `Add left ${field} settled at ${shown} (markup declares ${declared}) while the layout holds ${JSON.stringify(want)}`
          + ` | settled ${JSON.stringify(grownSettled.rows)} | control names ${JSON.stringify(grownSettled.widthNames)} | total ${grownSettled.total}`);
      }
      const paintedAfterAdd = await ensureChartView(page).then(() => paintedBox(page));
      assert(paintedAfterAdd.order.includes(missing), `the painted box is ${JSON.stringify(paintedAfterAdd.order)}`);
      await selectRow(page, missing);
      const deleteWrite = await applyAction(page, "delete");
      note("Delete published one revision", { revision: [deleteWrite.revisionBefore, deleteWrite.revisionAfter], writesRecorded: deleteWrite.issued });
      const shrunk = await dialogState(page);
      assert(!shrunk.rows.some((row) => row.field === missing), `Delete left ${missing} in the box: ${JSON.stringify(shrunk.rows.map((row) => row.field))}`);
      // Help's box is a box, not an empty frame: keep deleting until one element is left and the
      // dialog must refuse to go further, with the reason on the control rather than a silent no-op.
      let guard = null;
      for (let round = 0; round < 8; round += 1) {
        const current = await dialogState(page);
        if (current.rows.length <= 1) {
          guard = current;
          break;
        }
        await selectRow(page, current.rows[current.rows.length - 1].field);
        await applyAction(page, "delete");
      }
      assert(guard, "the box never came down to one element");
      assert(guard.rows.length === 1, `the box emptied to ${guard.rows.length} elements`);
      assert(guard.delete.disabled && guard.shiftUp.disabled && guard.shiftDown.disabled, `single-element controls: ${JSON.stringify({ delete: guard.delete, shiftUp: guard.shiftUp, shiftDown: guard.shiftDown })}`);
      const disabledReason = await page.evaluate(`(() => document.querySelector(${JSON.stringify(DIALOG)} + ' [name="chartBoxAction"][value="delete"]')?.getAttribute("title") ?? "")()`);
      assert(/at least one data element/i.test(disabledReason), `Delete's reason is ${JSON.stringify(disabledReason)}`);
      const afterGuard = await applyAction(page, "delete").catch((error) => String(error));
      // applyAction reports a disabled control by name, and a refused Delete must report exactly that
      // rather than write an empty box.
      assert(/apply delete: disabled/.test(afterGuard), `Delete on the last element reported ${JSON.stringify(afterGuard)}`);
      // The refusal is carried into the artifact as the page reported it, not as a sentence the
      // document already knows: which element survived, which controls were greyed, and the reason.
      const guardState = {
        rows: guard.rows.length,
        survivor: guard.rows[0].field,
        deleteDisabled: guard.delete.disabled,
        shiftUpDisabled: guard.shiftUp.disabled,
        shiftDownDisabled: guard.shiftDown.disabled,
        reason: disabledReason,
        refusedWith: String(afterGuard).split("\n")[0].slice(0, 120),
      };
      note("one-element guard", guardState);
      // Put the rest back through the same control so the run leaves a full box for S7. The palette is
      // read again each round because Add changes it, and an Add that loses the dialog is a real
      // defect: the run records what the page was doing (the lifecycle trace) and still fails the row.
      const addSteps = [];
      for (let round = 0; round < Object.keys(DEFAULT_SIZES).length; round += 1) {
        let current = await dialogState(page);
        if (!current.open) {
          note("restore had to reopen", { round, addOptions: current.addOptions });
          current = await openDialogByMenu(page);
        }
        const option = current.addOptions[0];
        if (!option) break;
        await page.evaluate(`(() => {
          const select = document.querySelector(${JSON.stringify(DIALOG)} + " [data-chart-box-add-field]");
          select.value = ${JSON.stringify(option)};
          select.dispatchEvent(new Event("change", { bubbles: true }));
        })()`);
        const step = await applyAction(page, "add").catch(async (error) => ({
          error: String(error && error.message ? error.message : error),
          trace: await dialogTrace(page).catch(() => null),
          dom: (await dialogState(page).catch(() => null))?.dialogs ?? null,
        }));
        // Whether the server took the write is a separate question from whether the dialog came
        // back, and the two have different causes: a rejected save leaves the shell on a stale
        // revision, a dropped reopen only costs the run its dialog. Read the stored map, not the
        // request counter, so the row says what the layout route actually holds.
        const held = await storedLayout(page).catch(() => null);
        addSteps.push([option, step?.error ?? "ok", held?.revision ?? null, sizeMapOf(held?.sizes), step?.trace ?? null]);
      }
      note("restore adds", addSteps);
      // Help keeps the dialog open across a list action so the box can be built up row by row
      // (pages.txt:7180 is a repeated choose-then-edit procedure). An Add that dismisses it fails the
      // unit even when the write landed, so the trace above is recorded and the claim is still made.
      const dropped = addSteps.filter(([, outcome]) => outcome !== "ok");
      assert(!dropped.length, `Add dismissed the chart box dialog ${dropped.length} time(s): ${JSON.stringify(dropped.map(([field, outcome]) => [field, outcome]))}`);
      const full = await dialogState(page);
      assert(full.rows.length === 5, `the box came back to ${full.rows.length} elements`);
      const stored = needStored(await storedLayout(page), "the Add/Delete round-trip left no stored box");
      assert(JSON.stringify(stored.template) === JSON.stringify(full.rows.map((row) => row.field)), `the server holds ${JSON.stringify(stored.template)}`);
      await capture(page, "s6-add-delete");
      await closeDialog(page);
      return { added: missing, freed, singleDelete: guardState, order: full.rows.map((row) => row.field), stored: stored.template, adds: addSteps.length };
    });

    await scenario("S7", "The box survives a reload of the app and comes back as the server stored it", async () => {
      const before = needStored(await storedLayout(page), "nothing was stored for the reload to read back");
      // Reading the stored box back is not a save. Every scenario above this line ends by waiting for
      // the page's writes to settle, so anything counted from here on was issued by the reload, the
      // re-entry, the reopen or the close - none of which Help documents as a write.
      const writesAtStart = (await settleWrites(page)).total;
      await page.navigate(`${baseUrl}/app?view=live`, null, "reload the workspace app");
      const reentered = await enterProject(page);
      const painted = await paintedBox(page);
      assert(JSON.stringify(painted.order) === JSON.stringify(before.template), `after reload the painted box is ${JSON.stringify(painted.order)}, the server holds ${JSON.stringify(before.template)}`);
      for (const field of before.template) {
        const want = before.sizes?.[field];
        const line = painted.sizes.find((item) => item.field === field);
        assert(line?.reported === `${want.width}x${want.height}`, `${field} reloaded as ${JSON.stringify(line?.reported)}, stored ${JSON.stringify(want)}`);
      }
      const state = await openDialogByMenu(page);
      assert(JSON.stringify(state.rows.map((row) => row.field)) === JSON.stringify(before.template), "the dialog reopened on a different box");
      await capture(page, "s7-reloaded");
      await closeDialog(page);
      const wroteOnReload = (await settleWrites(page)).total - writesAtStart;
      assert(wroteOnReload === 0, `the reload path issued ${wroteOnReload} layout write(s); Help's reload reads the stored box back and saves nothing`);
      // The counter above can only under-report a write that the page records late; the revision the
      // layout route settles on cannot, so the read-only claim is scored on it too.
      const revisionAfterReload = await settledRevision(page);
      assert(revisionAfterReload === before.revision, `the reload path moved the stored layout revision ${before.revision} -> ${revisionAfterReload}; Help's reload reads the box back and saves nothing`);
      return { revision: before.revision, revisionAfterReload, order: before.template, sizes: before.sizes, launcherReentry: reentered, writesOnReload: wroteOnReload };
    });

    await scenario("S8", "Cancel writes nothing and leaves the painted box exactly as it was", async () => {
      const paintedBefore = await paintedBox(page);
      const storedBefore = needStored(await storedLayout(page), "Cancel had no stored box to leave alone");
      const writesBefore = (await settleWrites(page)).total;
      const state = await openDialogByMenu(page);
      const field = state.rows[0].field;
      await setFieldInput(page, "width", field, 333);
      const cancelled = await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(DIALOG)} + " [data-dialog-cancel]");
        if (!button) return "missing";
        button.click();
        return "clicked";
      })()`);
      assert(cancelled === "clicked", `Cancel: ${cancelled}`);
      for (let attempt = 0; attempt < 40 && (await dialogState(page)).open; attempt += 1) await sleep(150);
      assert(!(await dialogState(page)).open, "Cancel did not close the dialog");
      await sleep(600);
      const writesAfterCancel = (await settleWrites(page)).total;
      assert(writesAfterCancel === writesBefore, `Cancel wrote to the layout route (${writesBefore} -> ${writesAfterCancel})`);
      const storedAfter = needStored(await storedLayout(page), "the stored box vanished during Cancel");
      assert(JSON.stringify(storedAfter.sizes?.[field]) === JSON.stringify(storedBefore.sizes?.[field]), `Cancel changed the stored size of ${field} to ${JSON.stringify(storedAfter.sizes?.[field])}`);
      assert(storedAfter.revision === storedBefore.revision, `Cancel bumped the layout revision (${storedBefore.revision} -> ${storedAfter.revision})`);
      const reopened = await openDialogByMenu(page);
      assert(reopened.rows.find((row) => row.field === field)?.width !== 333, "the typed draft survived Cancel");
      await capture(page, "s8-cancel");
      await closeDialog(page);
      const paintedAfter = await paintedBox(page);
      return {
        field,
        revision: storedAfter.revision,
        writes: writes(),
        boxUnchanged: JSON.stringify(paintedBefore.order) === JSON.stringify(paintedAfter.order),
        gridWidth: reopened.rows.find((row) => row.field === field)?.width,
      };
    });

    // Help's Top Layout Toolbar names a "Chart Box Template" control beside the same View menu entry
    // (pages.txt:3252-3253), so the toolbar row of the parity register is scored on the rail itself:
    // a click there has to raise the same dialog the menu and the chord do, and has to leave the
    // stored box alone when it is cancelled.
    await scenario("S9", "The Top Layout Toolbar control raises the same dialog and Cancel still writes nothing", async () => {
      const model = await railRowModel(page);
      note("rail model", model);
      assert(model.present, `the toolbar has no Chart Box control: ${JSON.stringify(model)}`);
      assert(model.visible, "the toolbar control is rendered but not visible in the bar");
      assert(!model.disabled, "the toolbar control is greyed");
      assert(model.command === "dialog.chart-box-template", `toolbar control command is ${JSON.stringify(model.command)}`);
      const storedBefore = needStored(await storedLayout(page), "the toolbar path had no stored box to compare against");
      const { state, writesBeforeOpen } = await openDialogByRail(page);
      assert(state.title === "Chart Box Template", `toolbar dialog title is ${JSON.stringify(state.title)}`);
      assert(JSON.stringify(state.headers) === JSON.stringify(["Field Name", "Width", "Height", "Selected"]), `toolbar grid headers: ${JSON.stringify(state.headers)}`);
      assert(state.legends.includes("Sample Box"), `toolbar fieldsets: ${JSON.stringify(state.legends)}`);
      assert(state.add.present && state.delete.present && state.shiftUp.present && state.shiftDown.present, "the toolbar dialog is missing a list action");
      // The rail raises the box the server holds, not a second copy of the surface.
      assert(JSON.stringify(state.rows.map((row) => row.field)) === JSON.stringify(storedBefore.template), `the toolbar raised ${JSON.stringify(state.rows.map((row) => row.field))}, the stored box is ${JSON.stringify(storedBefore.template)}`);
      assert(writesBeforeOpen === writes(), `opening the dialog from the toolbar wrote to the layout route (${writesBeforeOpen} -> ${writes()})`);
      await capture(page, "s9-toolbar");
      const cancelled = await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(DIALOG)} + " [data-dialog-cancel]");
        if (!button) return "missing";
        button.click();
        return "clicked";
      })()`);
      assert(cancelled === "clicked", `toolbar Cancel: ${cancelled}`);
      for (let attempt = 0; attempt < 40 && (await dialogState(page)).open; attempt += 1) await sleep(150);
      assert(!(await dialogState(page)).open, "the toolbar dialog stayed open after Cancel");
      await sleep(600);
      const wroteOnCancel = (await settleWrites(page)).total - writesBeforeOpen;
      assert(wroteOnCancel === 0, `the toolbar path issued ${wroteOnCancel} layout write(s) for a dialog that was cancelled`);
      const revisionAfterCancel = await settledRevision(page);
      assert(revisionAfterCancel === storedBefore.revision, `the toolbar path moved the stored layout revision ${storedBefore.revision} -> ${revisionAfterCancel}`);
      return {
        model,
        title: state.title,
        fields: state.rows.map((row) => row.field),
        actions: [state.add.present, state.delete.present, state.shiftUp.present, state.shiftDown.present],
        revision: storedBefore.revision,
        revisionAfterCancel,
        writesOnCancel: wroteOnCancel,
      };
    });

    // What the run leaves behind on the local demo tenant, stated rather than hidden: the box the
    // last scenario put on the server. Nothing here is restored through a direct API write, because
    // the unit's claim is about the dialog, and a hand-written layout would not be product state.
    const final = needStored(await storedLayout(page), "the run ended without a stored box");
    cleanup.push({
      storedTemplate: final.template,
      storedSizes: final.sizes,
      revision: final.revision,
      layoutPath: final.path,
      baselineTemplate: report.baseline.stored?.template ?? null,
      baselineHadStoredBox: Boolean(report.baseline.stored),
      note: "the demo project's layout box was edited through the dialog and left in its edited order",
    });

    log(`\nArtifacts: ${outDir}`);
    writeReport();
  } catch (error) {
    try {
      await capture(page, "failure");
    } catch { /* the page may already be gone */ }
    writeReport();
    await chrome.stop().catch(() => {});
    throw error;
  }

  if (exceptions.length || consoleErrors.length || apiFailures.length) {
    log(`EXCEPTIONS=${exceptions.length} CONSOLE_ERRORS=${consoleErrors.length} API_FAILURES=${apiFailures.length}`);
    for (const item of apiFailures) log(`  api failure ${item.status} ${item.url}`);
  }
  await chrome.stop();
  if (failures.length) {
    throw new Error(`SCENARIOS_FAILED: ${failures.map((entry) => `${entry.id}: ${entry.error}`).join(" | ")}`);
  }
}

try {
  await main().catch((error) => {
    log(String(error && error.stack ? error.stack : error));
    process.exitCode = 1;
  });
} finally {
  // The harness calls main() from module scope, so this is the only teardown it has. Nothing else
  // will stop the preview it booted, and a report written inside main() is already on disk here.
  if (witness) await witness.stop();
}
