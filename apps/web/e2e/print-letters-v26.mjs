#!/usr/bin/env node
/**
 * Version 26 File > Page Setup / Print Setup acceptance (CB-19).
 *
 * Two keyboard rows in docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv are still recorded
 * BLOCKED/STATIC from the 2026-12-01 stage41 cut, on premises this tree no longer satisfies:
 *
 *   ENG-KEY-K004 (Alt-F, U "Page Setup") - "the row bound to U is absent from the menu" and
 *   "Page Setup is modelled as file.settings on E".
 *   ENG-KEY-K005 (Alt-F, S "Print Setup") - "the row bound to S is file.save-layout command=layout.save".
 *
 * Help v26 gives both letters in *Using Hot Keys* (`docs/reference/help/engineering-v26/pages.txt:2043-2044`,
 * PDF p.42 / printed p.13) and describes the surfaces in the File menu table (`:2758-2765` Page Setup -
 * "define page size and orientation, set scaling options, change the size of margins, and define a header
 * and footer", PDF p.55 / printed p.26 - and `:2766-2770` Print Setup - "select a printer and define
 * printer properties"). This run measures what CUBI actually does on those two letters, and it measures
 * the parts of Help's description that the surface does not carry, so the register cell quotes a run
 * rather than a reading of the source.
 *
 * Nothing here asserts a native print sheet: `window.print` is replaced with a counter before the print
 * rows are pressed, which proves the row reaches the browser's print pass and nothing more.
 *
 * Usage (against an already-running preview):
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4216 node e2e/print-letters-v26.mjs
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
const outDir = join(artifactsDir, "print-letters-v26");
// The whole directory belongs to this run: a frame left behind by an earlier run would be copied into
// docs/ as if this witness had taken it.
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });

// Which bytes the browser was served is a fact the artifact carries, not a claim a PR body makes.
// The preview serves apps/web/dist/web/src/*.bundle.js rather than the TypeScript, so a stale bundle
// is the one way this file could report green about code that no longer exists. Every built bundle is
// hashed on disk and again over HTTP, a mismatch aborts before Chrome starts, and the fingerprint
// goes into the JSON so a reader can reproduce it.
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
// Every time a scenario had to walk the launcher to get back into the desktop shell, with the project
// ids that refused to mount on the way. S5 reloads the page, so this is not a theoretical field.
const reentryLog = [];
// The storage key OK wrote in S4, kept so the reload in S5 can prove it restored the *same* record
// rather than a fresh default that happens to look alike.
let storedKeyAtOk = null;

const dialogSelector = 'dialog[data-desktop-dialog="page-setup"]';
const formSelector = '[data-dialog-form="page-setup"]';
const STORAGE_PREFIX = "cubi:workspace-page-setup:v1";
const STYLE_SELECTOR = "style[data-cubi-page-setup]";
const MARGIN_EDGES = ["Top", "Right", "Bottom", "Left"];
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
  // against the scenario list. A frame is listed only when the file exists; a frame that failed to
  // write is reported under framesMissing instead of being claimed.
  shotIndex += 1;
  const file = `print-letters-v26/${String(shotIndex).padStart(2, "0")}-${name}.png`;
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

/** Writes are counted separately because Help's Page Setup is a paper contract, not a data mutation. */
function countWrites() {
  return apiCalls.filter((call) => call.kind === "request" && ["POST", "PUT", "PATCH", "DELETE"].includes(call.method) && call.url.includes("/api/")).length;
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

const letter = (key, code, virtual) => ({ key, code, windowsVirtualKeyCode: virtual, nativeVirtualKeyCode: virtual });
const KEY = {
  altF: { key: "f", code: "KeyF", windowsVirtualKeyCode: 70, nativeVirtualKeyCode: 70, modifiers: 1 },
  u: letter("u", "KeyU", 85),
  s: letter("s", "KeyS", 83),
  v: letter("v", "KeyV", 86),
  p: letter("p", "KeyP", 80),
};

/**
 * A token that changes every time the shell re-renders. The product rebuilds the whole desktop with
 * `host.innerHTML = ...` (workspace-desktop-shell.ts:2188), which throws the old menubar away, so the
 * identity of the `[data-desktop-shell]` node is a direct measure of "the page settled". The token is
 * stamped on the node itself, so it survives an evaluate boundary without touching product code.
 */
async function shellRenderToken(page) {
  return page.evaluate(`(() => {
    const shell = document.querySelector("[data-desktop-shell]");
    if (!shell) return null;
    window.__cubiProbeSeq = (window.__cubiProbeSeq ?? 0) + 1;
    if (!shell.__cubiProbeId) shell.__cubiProbeId = window.__cubiProbeSeq;
    return shell.__cubiProbeId;
  })()`);
}

/**
 * Wait until the shell stops re-rendering. The boot reads land asynchronously after the project mounts,
 * and each landing rebuilds the menubar - measured on the served build (cb19-settle-probe, 2026-12-11):
 * five rebuilds in the 12 s after the activity grid first appears, with up to 1.8 s between two of them,
 * which is what silently closed the File menu mid-measure and what can swallow a chord between Alt+F and
 * the letter. So require stablePolls unchanged reads of the node identity, and report the render count:
 * a settle wait that passed unnoticed is not a settle wait.
 */
async function waitForShellSettled(page, { stablePolls = 6, pollMs = 500, budgetMs = 90000 } = {}) {
  const startedAt = Date.now();
  let previous = null;
  let stable = 0;
  let renders = 0;
  while (Date.now() - startedAt <= budgetMs) {
    const token = await shellRenderToken(page);
    if (token === null) {
      stable = 0;
      previous = null;
      await sleep(pollMs);
      continue;
    }
    if (token === previous) {
      stable += 1;
    } else {
      renders += 1;
      previous = token;
      stable = 0;
    }
    if (stable >= stablePolls) return { renders, stablePolls: stable, settledAfterMs: Date.now() - startedAt };
    await sleep(pollMs);
  }
  assert(false, `the shell was still re-rendering ${Math.round((Date.now() - startedAt) / 1000)}s in (${renders} renders seen)`);
}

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

async function openFileMenu(page, { rounds = 12, settleMs = 700 } = {}) {
  // The shell opens the focused menubar trigger (focus-follows-arrow), so the File menu may already be
  // expanded when a scenario begins; a bare trigger.click() would TOGGLE it closed - drive it to "open"
  // idempotently, through the real click handler. And because the shell rebuilds its entire menubar on
  // every render (`host.innerHTML = ...`, workspace-desktop-shell.ts:2188) while the boot reads land
  // asynchronously, a menu raised too early is quietly replaced by a hidden one: the rows keep their
  // data-desktop-item attributes while getClientRects() drops to zero. So require that the menu is STILL
  // open and painted a quarter-second after it was raised, and raise it again until it is. A row is only
  // ever scored while a user could actually see it.
  let last = null;
  for (let round = 0; round < rounds; round += 1) {
    const raised = await page.evaluate(`(() => {
      const triggers = [...document.querySelectorAll('[data-desktop-menu="workspace"]')]
        .filter((element) => element.getClientRects().length > 0);
      if (!triggers.length) return { ok: false, why: "no visible File trigger", triggers: 0 };
      const trigger = triggers[0];
      const host = trigger.closest("[data-desktop-shell]")?.parentElement ?? document;
      const popup = host.querySelector('[data-desktop-popup="workspace"]');
      const isOpen = () => Boolean(popup && !popup.hidden && popup.getClientRects().length > 0);
      if (trigger.getAttribute("aria-expanded") === "true") trigger.click();
      if (!isOpen()) trigger.click();
      return {
        ok: isOpen(),
        triggers: triggers.length,
        expanded: trigger.getAttribute("aria-expanded"),
        hidden: popup ? popup.hidden : "no-popup",
        rows: popup ? popup.querySelectorAll("[data-desktop-item]").length : 0,
      };
    })()`);
    if (!raised.ok) {
      last = { raised, painted: 0 };
      await sleep(settleMs);
      continue;
    }
    await sleep(250);
    const model = await fileMenuModel(page);
    const painted = (model || []).filter((row) => row.visible).length;
    last = { raised, rows: model ? model.length : "no popup a quarter-second later", painted };
    if (painted > 0) return model;
    await sleep(settleMs);
  }
  assert(false, `the File menu never stayed open with painted rows: ${JSON.stringify(last)}`);
}

/** The whole File menu as the live shell renders it: id, access letter, command, shortcut, label. */
async function fileMenuModel(page) {
  return page.evaluate(`(() => {
    const trigger = [...document.querySelectorAll('[data-desktop-menu="workspace"]')]
      .find((element) => element.getClientRects().length > 0);
    // Same host the product resolves (workspace-desktop-shell.ts:2281 popupFor), so a second shell
    // instance in the document can never be the one measured.
    const host = trigger ? (trigger.closest("[data-desktop-shell]")?.parentElement ?? document) : document;
    const popup = host.querySelector('[data-desktop-popup="workspace"]');
    if (!popup) return null;
    return [...popup.querySelectorAll("[data-desktop-item]")].map((row) => ({
      id: row.getAttribute("data-desktop-item"),
      access: row.getAttribute("data-desktop-item-access") ?? "",
      command: row.getAttribute("data-desktop-command") ?? "",
      shortcut: (row.querySelector(".cp-menubar-item-shortcut")?.textContent ?? "").trim(),
      label: (row.textContent || "").trim().replace(/\\s+/g, " "),
      visible: row.getClientRects().length > 0,
      disabled: row.hasAttribute("disabled"),
    }));
  })()`);
}

/** Read one row out of the live model, so a claim names the row it saw rather than a line of source. */
function rowById(model, id) {
  return (model || []).find((row) => row.id === id) ?? null;
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    if (!dialog || !dialog.open) return { open: false };
    const text = (selector) => dialog.querySelector(selector)?.textContent?.trim() ?? "";
    const field = (name) => dialog.querySelector('[name="' + name + '"]');
    const options = (name) => [...(field(name)?.querySelectorAll("option") ?? [])].map((o) => o.value);
    const selected = (name) => field(name)?.value ?? null;
    const margins = ${JSON.stringify(MARGIN_EDGES)}.map((edge) => {
      const input = field("pageSetupMargin" + edge);
      return { edge, name: "pageSetupMargin" + edge, value: input?.value ?? null, min: input?.getAttribute("min") ?? null, max: input?.getAttribute("max") ?? null, step: input?.getAttribute("step") ?? null, type: input?.getAttribute("type") ?? null };
    });
    const groups = [...dialog.querySelectorAll("fieldset legend")].map((legend) => (legend.textContent || "").trim().replace(/\\s+/g, " "));
    return {
      open: true,
      title: text("h2"),
      groups,
      sizeOptions: options("pageSetupSize"),
      orientationOptions: options("pageSetupOrientation"),
      size: selected("pageSetupSize"),
      orientation: selected("pageSetupOrientation"),
      margins,
      note: text(".cp-dialog-note"),
      hasOk: Boolean(dialog.querySelector("[data-dialog-ok]")),
      hasCancel: Boolean(dialog.querySelector("[data-dialog-cancel]")),
      hasDefault: Boolean(dialog.querySelector("[data-dialog-default]")),
      otherOpenDialogs: [...document.querySelectorAll("dialog")].filter((d) => d.open && d !== dialog).map((d) => d.getAttribute("data-desktop-dialog") ?? "anonymous"),
    };
  })()`);
}

/** What the print pass will read: the injected @page rule and every stored page-setup key. */
async function paperState(page) {
  return page.evaluate(`(() => {
    const style = document.head.querySelector(${JSON.stringify(STYLE_SELECTOR)});
    const keys = [];
    for (let i = 0; i < localStorage.length; i += 1) {
      const key = localStorage.key(i);
      if (!key || !key.startsWith(${JSON.stringify(STORAGE_PREFIX)})) continue;
      keys.push({ key, raw: localStorage.getItem(key) });
    }
    return {
      stylePresent: Boolean(style),
      css: style ? String(style.textContent ?? "").replace(/\\s+/g, " ").trim() : null,
      keys: keys.sort((a, b) => a.key.localeCompare(b.key)),
    };
  })()`);
}

/** Every control the dialog offers, so "Help's X is not offered" is a measurement rather than a guess. */
async function helpFieldAudit(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    if (!dialog) return null;
    const inNote = (el) => Boolean(el.closest && el.closest(".cp-dialog-note"));
    const flat = (el) => String(el.textContent || "").replace(/\\s+/g, " ").trim();
    // Capability is counted from controls only. The dialog's own note sentence names the tabs it does not
    // offer ("Help's header and footer tabs are not offered"), so a word hit in that prose is not a control
    // and must not be able to satisfy, or fake, an absence.
    const controls = [...dialog.querySelectorAll("input, select, button, legend, label, [data-desktop-tab], [role=tab]")]
      .filter((el) => !inNote(el));
    const named = [...dialog.querySelectorAll("[name]")].filter((el) => !inNote(el)).map((el) => el.getAttribute("name"));
    const haystack = controls
      .map((el) => [String(el.getAttribute("name") ?? ""), String(el.getAttribute("data-desktop-tab") ?? ""), el.tagName, flat(el)].join(" "))
      .join(" | ")
      .toLowerCase();
    const noteText = [...dialog.querySelectorAll(".cp-dialog-note")].map(flat).filter(Boolean).join(" || ");
    const words = (re) => (haystack.match(re) || []).length;
    const noteWords = (re) => (noteText.toLowerCase().match(re) || []).length;
    const attrs = (selector, name) => [...dialog.querySelectorAll(selector)].map((el) => el.getAttribute(name)).filter(Boolean);
    return {
      controlNames: named,
      controlCount: controls.length,
      paperSize: named.includes("pageSetupSize"),
      orientation: named.includes("pageSetupOrientation"),
      margins: ${JSON.stringify(MARGIN_EDGES)}.every((edge) => named.includes("pageSetupMargin" + edge)),
      scalingControls: words(/scale|scaling|fit to|shrink/),
      headerControls: words(/header/),
      footerControls: words(/footer/),
      optionsControls: words(/options/),
      printerControls: words(/printer|paper source|propert/),
      tabs: controls.filter((el) => el.matches("[data-desktop-tab], [role=tab]")).map(flat).filter(Boolean),
      // The structural reading, for the assertions CB-42's harness-side half replaces the word counts with: the tab
      // buttons and the panels they switch between, the three scaling modes with their number fields, the header and
      // footer band fields, and the Options tab's own controls. Names, not mentions.
      tabButtons: attrs("[data-page-setup-tab]", "data-page-setup-tab"),
      panels: attrs("[data-page-setup-panel]", "data-page-setup-panel"),
      scalingModes: [...dialog.querySelectorAll('input[name="pageSetupScalingMode"]')].map((el) => el.value),
      scalingFields: named.filter((n) => /^pageSetup(Scaling|Fit)/.test(n)),
      headerFields: named.filter((n) => /^pageSetupHeader/.test(n)),
      footerFields: named.filter((n) => /^pageSetupFooter/.test(n)),
      optionFields: named.filter((n) => /^pageSetup(Print|Timescale|Break)/.test(n)),
      legends: controls.filter((el) => el.tagName === "LEGEND").map(flat).filter(Boolean),
      noteText,
      noteMentions: {
        scaling: noteWords(/scale|scaling|fit to|shrink/),
        header: noteWords(/header/),
        footer: noteWords(/footer/),
        options: noteWords(/options/),
        printer: noteWords(/printer/),
      },
    };
  })()`);
}

/**
 * Press one Page Setup tab and read what the dialog shows afterwards. The switch is display only
 * (workspace-desktop-shell.ts:3986 -> syncPageSetupTab), and the handler is a delegated click listener, so the
 * attributes are already moved when `button.click()` returns. What is measured is the promise the tabs make: the
 * clicked tab's panel becomes the visible one and it alone carries aria-selected.
 */
async function openPageSetupTab(page, tab) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    if (!dialog || !dialog.open) return { clicked: "dialog not open", visiblePanel: null, selected: null, controls: 0 };
    const button = dialog.querySelector('[data-page-setup-tab="' + ${JSON.stringify(tab)} + '"]');
    if (!button) return { clicked: "missing", visiblePanel: null, selected: null, controls: 0 };
    if (button.disabled) return { clicked: "disabled", visiblePanel: null, selected: null, controls: 0 };
    button.click();
    const visible = [...dialog.querySelectorAll("[data-page-setup-panel]")].filter((panel) => !panel.hasAttribute("hidden")).map((panel) => panel.getAttribute("data-page-setup-panel"));
    const selected = [...dialog.querySelectorAll("[data-page-setup-tab]")].filter((el) => el.getAttribute("aria-selected") === "true").map((el) => el.getAttribute("data-page-setup-tab"));
    const measurable = [...dialog.querySelectorAll("input, select, button")].filter((el) => !el.closest(".cp-dialog-note") && el.getClientRects().length > 0);
    return { clicked: "clicked", visiblePanel: visible.join("|") || "none", selected: selected.join("|") || "none", controls: measurable.length };
  })()`);
}

async function waitDialogOpen(page, label, timeoutMs = 15000) {
  await page.waitForSelector(`${dialogSelector}[open]`, label, timeoutMs);
  const state = await dialogState(page);
  assert(state.open, `${label}: the dialog reports closed`);
  return state;
}

async function closeDialog(page) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (!(await dialogState(page)).open) {
      await sleep(250);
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
 * Open Page Setup the way a user does - File menu, then the row - after settling any dialog an
 * earlier scenario left on screen. A modal dialog owns the keyboard, so the File trigger cannot be
 * clicked while one is open.
 */
async function openByMenu(page) {
  if ((await dialogState(page)).open) {
    const closed = await closeDialog(page);
    assert(closed, "the Page Setup dialog left open by the previous scenario would not close");
  }
  const mounted = await page.evaluate(`(() => [...document.querySelectorAll('[data-desktop-menu="workspace"]')]
    .some((element) => element.getClientRects().length > 0))()`);
  if (!mounted) {
    const reentry = await openFirstProject(page, ENTRY_PROJECT);
    reentryLog.push({ at: "openByMenu", id: reentry.id, unopenable: reentry.unopenable });
  }
  const row = rowById(await openFileMenu(page), "file.page-setup");
  assert(row, "the File menu has no Page Setup row");
  assert(!row.disabled, "the Page Setup row is disabled");
  const clicked = await page.evaluate(`(() => {
    const element = document.querySelector('[data-desktop-item="file.page-setup"]');
    if (!element) return "missing";
    element.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `File row click: ${clicked}`);
  return waitDialogOpen(page, "Page Setup dialog raised from the File menu");
}

/** The same surface raised by Help's chord: Alt+F opens File, U runs the row. */
async function openByChord(page, key) {
  if ((await dialogState(page)).open) {
    const closed = await closeDialog(page);
    assert(closed, "the Page Setup dialog left open by the previous scenario would not close");
  }
  const mounted = await page.evaluate(`(() => [...document.querySelectorAll('[data-desktop-menu="workspace"]')]
    .some((element) => element.getClientRects().length > 0))()`);
  if (!mounted) {
    const reentry = await openFirstProject(page, ENTRY_PROJECT);
    reentryLog.push({ at: "openByChord", id: reentry.id, unopenable: reentry.unopenable });
  }
  await waitForShellSettled(page);
  await focusShell(page);
  await pressKey(page, KEY.altF);
  const menuUp = await page.evaluate(`(() => {
    const popup = document.querySelector('[data-desktop-popup="workspace"]');
    return Boolean(popup) && popup.getClientRects().length > 0;
  })()`);
  assert(menuUp, "Alt+F did not open the File menu");
  await pressKey(page, KEY[key]);
  return { menuOpened: true };
}

/** Set a paper field the way a user does: focus, type/select, then blur so the control holds it. */
async function setPaperField(page, name, value) {
  const set = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    if (!dialog || !dialog.open) return "dialog not open";
    const field = dialog.querySelector('[name="' + ${JSON.stringify(name)} + '"]');
    if (!field) return "missing";
    if (field.tagName === "SELECT") {
      field.value = ${JSON.stringify(value)};
      if (field.value !== ${JSON.stringify(value)}) return "option " + ${JSON.stringify(value)} + " does not exist";
    } else {
      field.focus();
      field.value = ${JSON.stringify(value)};
      field.dispatchEvent(new Event("input", { bubbles: true }));
      field.dispatchEvent(new Event("change", { bubbles: true }));
      field.blur();
      if (field.value !== ${JSON.stringify(String(value))}) return "number rejected " + ${JSON.stringify(String(value))};
    }
    return "set";
  })()`);
  assert(set === "set", `setting ${name}=${value}: ${set}`);
  await sleep(150);
}

async function clickDialogButton(page, attribute) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(dialogSelector)} + " [${attribute}]");
    if (!button) return "missing";
    if (button.disabled) return "disabled";
    button.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `${attribute}: ${clicked}`);
}

/**
 * After Default the app re-renders and reopens the freshly built dialog - the shell's reset passes
 * `keepOpen: true` for page-setup (workspace-desktop-shell.ts:3954) - so wait for that reopened dialog.
 * OK is not this path: `keepOpen` is false for OK (workspace-desktop-shell.ts:4428), and Help p.111 names
 * Apply as the button that "see[s] your selections without closing this dialog box".
 */
async function waitReopened(page, timeoutMs = 12000) {
  for (let waited = 0; waited < timeoutMs; waited += 250) {
    const state = await dialogState(page);
    if (state.open) return state;
    await sleep(250);
  }
  assert(false, `the Page Setup dialog did not reopen ${Math.round(timeoutMs / 1000)}s after the button`);
}

/** The other half of the same contract: OK closes. Spinning here instead of assuming it proves the close. */
async function waitClosed(page, timeoutMs = 12000) {
  for (let waited = 0; waited < timeoutMs; waited += 250) {
    if (!(await dialogState(page)).open) return true;
    await sleep(250);
  }
  return !(await dialogState(page)).open;
}

/** The project register as the product renders it, or the launcher cards it falls back to. */
async function registerRows(page, timeoutMs = 20000) {
  const shellRows = async () => page.evaluate(`(() => [...document.querySelectorAll("[data-project-row]")].map((row) => ({
    id: row.getAttribute("data-project-row"),
    domain: row.getAttribute("data-project-domain") ?? "",
  })))()`);
  for (let waited = 0; waited <= timeoutMs; waited += 250) {
    if ((await shellRows()).length) return shellRows();
    const launcher = await page.evaluate(`(() => [...document.querySelectorAll(".cp-project-option[data-project-id]")].map((b) => b.getAttribute("data-project-id")))()`);
    if (launcher.length) return launcher.map((id) => ({ id, domain: "" }));
    await sleep(250);
  }
  const seen = await page.evaluate(`(() => ({
    cards: document.querySelectorAll(".cp-project-option[data-project-id]").length,
    dialogs: [...document.querySelectorAll("dialog")].filter((d) => d.open).length,
    body: (document.body.innerText || "").replace(/\\s+/g, " ").slice(0, 120),
  }))()`);
  assert(false, `no project register on either surface after ${Math.round(timeoutMs / 1000)}s: ${JSON.stringify(seen)}`);
}

/**
 * Open a project that actually reaches the desktop shell, and report the ones that did not.
 * A shared-reference project (CUBI-REF-*) does not mount - the launcher defect recorded as its own
 * reference row - so the witness names the ids it had to skip instead of pretending they opened.
 */
async function openFirstProject(page, preferred) {
  const tried = [];
  for (let round = 0; round < 4; round += 1) {
    const rows = await registerRows(page, round ? 75000 : 20000);
    const order = preferred && rows.some((row) => row.id === preferred)
      ? [preferred, ...rows.map((row) => row.id).filter((id) => id !== preferred)]
      : rows.map((row) => row.id);
    const candidateId = order.find((id) => !tried.includes(id));
    if (!candidateId) break;
    const clicked = await openProjectFromRegister(page, candidateId);
    let mounted = false;
    for (let waited = 0; waited <= 12000 && !mounted; waited += 250) {
      mounted = await page.evaluate(`(() => Boolean(document.querySelector('[data-project-tab="${candidateId}"]')))()`);
      if (!mounted) await sleep(250);
    }
    if (mounted) {
      await sleep(1200);
      return { id: candidateId, unopenable: tried, clicked };
    }
    tried.push(candidateId);
    await page.navigate(`${baseUrl}/app?view=live`, null, "launcher after an unopenable project");
  }
  assert(false, `no project in the register opened into a desktop tab; unopenable: ${JSON.stringify(tried)}`);
}

/**
 * Where the page sits: the project whose desktop tab is mounted, and whether a register is on screen.
 */
async function surfaceState(page) {
  return page.evaluate(`(() => ({
    url: location.href.replace(location.origin, ""),
    tab: document.querySelector(".cp-project-tabs [data-project-tab]")?.getAttribute("data-project-tab") ?? null,
    rows: document.querySelectorAll("[data-project-row]").length,
    cards: document.querySelectorAll(".cp-project-option[data-project-id]").length,
    shell: document.querySelectorAll("[data-desktop-menu]").length,
  }))()`);
}

/**
 * Get back inside a project after a reload. Measured on the served build: reloading /app?view=live
 * restores the last project by itself - within a few seconds the URL carries &project=<id> and the
 * desktop tab is mounted with no register and no launcher card on screen. The witness accepts that
 * restore as the reload's own answer and only falls back to the register when one appears.
 */
async function backInsideProject(page, preferred, budgetMs = 90000) {
  for (let waited = 0; waited <= budgetMs; waited += 500) {
    const state = await surfaceState(page);
    if (state.tab) {
      const settle = await waitForShellSettled(page);
      return {
        id: state.tab,
        reachedBy: state.tab === preferred ? "the reload restored the project itself" : `the reload restored ${state.tab}`,
        state,
        settle,
        unopenable: [],
      };
    }
    if (state.rows || state.cards) {
      const opened = await openFirstProject(page, preferred);
      const settle = await waitForShellSettled(page);
      return { id: opened.id, reachedBy: "opened from the register after the reload", state, settle, unopenable: opened.unopenable };
    }
    await sleep(500);
  }
  const seen = await surfaceState(page);
  assert(false, `${Math.round(budgetMs / 1000)}s after the reload there is neither a mounted project tab nor a project register: ${JSON.stringify(seen)}`);
}

async function openProjectFromRegister(page, projectId) {

  return page.evaluate(`(() => {
    const button = document.querySelector('[data-project-row="${projectId}"] [data-project-open]')
      || document.querySelector('[data-project-select="${projectId}"]')
      || document.querySelector('.cp-project-option[data-project-id="${projectId}"]');
    if (!button) return "missing";
    if (button.hasAttribute("disabled")) return "disabled";
    button.click();
    return "clicked";
  })()`);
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
    if (url.includes("/api/")) {
      apiCalls.push({ kind: "request", method: params.request.method, url: url.replace(baseUrl, ""), at: Date.now() });
    }
    if (url.includes("/api/") && params.response?.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  // A confirm() would block the CDP calls that follow it, so it is answered here and recorded; S8
  // has to be able to say whether the browser asked anything at all.
  page.cdp.on("Page.javascriptDialogOpening", (params) => {
    confirmPrompts.push({ at: new Date().toISOString(), type: params.type, message: String(params.message ?? "").slice(0, 240) });
    page.cdp.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => undefined);
  });

  const report = {
    contract: "cubi-page-setup-print.v1",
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
    writeFileSync(join(outDir, "print-letters-v26.json"), JSON.stringify(report, null, 2));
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

    // The starting point of every claim below: what the print pass reads before this run touches it.
    // Nothing is measured while the boot is still repainting the menubar.
    report.shellSettle = await waitForShellSettled(page);
    report.baseline = {
      paper: await paperState(page),
      storedKeys: (await paperState(page)).keys.map((entry) => entry.key),
    };

    await scenario("S1", "File carries Page Setup on U and Print Setup on S, and neither row is the old premise", async () => {
      const model = await openFileMenu(page);
      assert(model && model.length, "the File menu rendered no rows");
      const painted = model.filter((row) => row.visible).length;
      const pageSetup = rowById(model, "file.page-setup");
      const printSetup = rowById(model, "file.print-setup");
      assert(pageSetup, "the File menu has no file.page-setup row");
      assert(printSetup, "the File menu has no file.print-setup row");
      assert(pageSetup.access === "u", `Page Setup access key is ${JSON.stringify(pageSetup.access)}, Help says u`);
      assert(printSetup.access === "s", `Print Setup access key is ${JSON.stringify(printSetup.access)}, Help says s`);
      assert(pageSetup.command === "dialog.page-setup", `Page Setup command is ${JSON.stringify(pageSetup.command)}`);
      assert(pageSetup.visible && !pageSetup.disabled, `Page Setup row: visible=${pageSetup.visible} disabled=${pageSetup.disabled}`);
      assert(printSetup.visible && !printSetup.disabled, `Print Setup row: visible=${printSetup.visible} disabled=${printSetup.disabled}`);
      assert(/Alt\+F, ?U/i.test(pageSetup.shortcut), `Page Setup shortcut text is ${JSON.stringify(pageSetup.shortcut)}`);
      assert(/Alt\+F, ?S/i.test(printSetup.shortcut), `Print Setup shortcut text is ${JSON.stringify(printSetup.shortcut)}`);
      // The two premises the BLOCKED cells still recite: "the row bound to U is absent", and S is
      // file.save-layout. Both are read here so the register's retired wording is answered by a
      // measurement instead of by another reading of the source.
      const onU = model.filter((row) => row.access === "u").map((row) => row.id);
      const onS = model.filter((row) => row.access === "s").map((row) => row.id);
      const saveLayout = rowById(model, "file.save-layout");
      const settingsRow = rowById(model, "file.settings");
      await capture(page, "s1-file-menu");
      return {
        rows: model.length,
        paintedRows: painted,
        pageSetup,
        printSetup,
        letters: { u: onU, s: onS },
        saveLayout: saveLayout ? { id: saveLayout.id, access: saveLayout.access, command: saveLayout.command } : "no file.save-layout row",
        settingsRow: settingsRow ? { id: settingsRow.id, access: settingsRow.access } : "no file.settings row in the File menu",
        printPreview: rowById(model, "file.print-preview") ?? null,
        print: rowById(model, "file.print") ?? null,
      };
    });

    await scenario("S2", "Alt-F, U opens a real Page Setup dialog carrying Help's paper fields", async () => {
      const before = await dialogState(page);
      assert(!before.open, "the dialog was already open before the chord");
      await openByChord(page, "u");
      const state = await waitDialogOpen(page, "Page Setup dialog raised by Alt-F, U");
      assert(state.title === "Page Setup", `dialog title is ${JSON.stringify(state.title)}`);
      // Help's File-menu paragraph names page size, orientation and margins; the shipped option set
      // is read off the live select rather than from PAGE_SETUP_SIZES, so the cell quotes the page.
      assert(state.sizeOptions.length === 6, `paper sizes offered: ${JSON.stringify(state.sizeOptions)}`);
      assert(state.orientationOptions.join("|") === "portrait|landscape", `orientations offered: ${JSON.stringify(state.orientationOptions)}`);
      assert(state.margins.every((margin) => margin.type === "number" && margin.min === "0" && margin.max === "60"), `margin inputs: ${JSON.stringify(state.margins)}`);
      assert(state.groups.length >= 2, `field groups: ${JSON.stringify(state.groups)}`);
      assert(state.hasOk && state.hasCancel && state.hasDefault, `footer buttons: ok=${state.hasOk} cancel=${state.hasCancel} default=${state.hasDefault}`);
      await capture(page, "s2-alt-f-u");
      return {
        title: state.title,
        groups: state.groups,
        sizeOptions: state.sizeOptions,
        orientationOptions: state.orientationOptions,
        opened: { size: state.size, orientation: state.orientation },
        margins: state.margins.map((margin) => `${margin.edge}=${margin.value} (${margin.min}-${margin.max})`),
        otherOpenDialogs: state.otherOpenDialogs,
      };
    });

    await scenario("S3", "The dialog's control set, measured against what Help's paragraph promises", async () => {
      const audit = await helpFieldAudit(page);
      assert(audit, "the dialog closed between S2 and S3");
      assert(audit.paperSize, "no page-size control although S2 read one");
      assert(audit.orientation, "no orientation control although S2 read one");
      assert(audit.margins, "not all four margin controls are present");
      // CB-42's harness-side half. The reading booked on 2026-12-11 (`edcd33637`, head of the artifact
      // docs/workspace/evidence/line5-print-letters-v26-2026-12-11/print-letters-v26.json: scaling 0, header 0,
      // footer 0, options 0, tabs []) asserted four absences that CB-29 (scaling), CB-30 (header/footer bands) and
      // CB-31 (Options tab) have since filled; CI proved it by failing here on "a scaling control exists: 1 hit(s)"
      // (run 51281458996). CB-42 corrected the register row for that drift on 2026-12-17 and left this scenario
      // asserting the old reading. The assertions now take Help's own shape - a named control per promised field,
      // read off the live dialog - so the row claims what the surface carries and refuses the day it stops.
      assert(audit.scalingControls >= 1, `no scaling control although Help's File-menu paragraph promises scaling: ${audit.scalingControls} hit(s)`);
      assert(audit.scalingModes.join("|") === "percent|fit-pages|fit-timescale", `scaling modes offered: ${JSON.stringify(audit.scalingModes)}`);
      assert(["pageSetupScalingPercent", "pageSetupFitWide", "pageSetupFitTall", "pageSetupFitTimescaleWide"].every((n) => audit.scalingFields.includes(n)), `scaling fields: ${JSON.stringify(audit.scalingFields)}`);
      assert(audit.headerFields.length >= 3, `header band fields: ${JSON.stringify(audit.headerFields)}`);
      assert(audit.footerFields.length >= 3, `footer band fields: ${JSON.stringify(audit.footerFields)}`);
      assert(audit.optionFields.length >= 1, `Options tab fields: ${JSON.stringify(audit.optionFields)}`);
      // The Page Setup dialog box page (pages.txt:33748-33753) names the tabs, and PAGE_SETUP_TABS is the shipped
      // set, so the tab row and the panel set are both read by name rather than counted by word.
      assert(audit.tabButtons.join("|") === "page|margins|header|footer|options", `tab buttons rendered: ${JSON.stringify(audit.tabButtons)}`);
      assert(audit.panels.join("|") === "page|margins|header|footer|options", `panels rendered: ${JSON.stringify(audit.panels)}`);
      // The one promised control the product still does not have. Kept as an assertion, not dropped: the day a
      // printer chooser ships, this scenario refuses and ENG-KEY-K005's row moves with it, instead of the gap
      // ageing quietly the way the four absences above did.
      assert(audit.printerControls === 0, `a printer control exists inside Page Setup: ${audit.printerControls} hit(s) - ENG-KEY-K005's open call needs its row re-booked`);
      // Tabs that exist but switch nothing are the CB-37 class of defect, so each tab is pressed and its panel has
      // to become the visible one. The switch is display only, so the dialog is back on the Page tab by the end.
      const switching = [];
      for (const tab of audit.tabButtons) {
        const state = await openPageSetupTab(page, tab);
        assert(state.clicked === "clicked", `${tab}: the tab button is not pressable (${state.clicked})`);
        assert(state.visiblePanel === tab, `clicking ${tab} left the visible panel ${JSON.stringify(state.visiblePanel)}`);
        assert(state.selected === tab, `clicking ${tab} left aria-selected on ${JSON.stringify(state.selected)}`);
        assert(state.controls >= 3, `the ${tab} panel shows ${state.controls} measurable control(s)`);
        switching.push(`${tab}=${state.controls}`);
      }
      const back = await openPageSetupTab(page, "page");
      assert(back.visiblePanel === "page" && back.selected === "page", `S3 ended off the Page tab: ${JSON.stringify(back)}`);
      await capture(page, "s3-field-audit");
      return {
        controlNames: audit.controlNames,
        controlCount: audit.controlCount,
        offered: {
          paperSize: audit.paperSize,
          orientation: audit.orientation,
          margins: audit.margins,
          scalingModes: audit.scalingModes,
          scalingFields: audit.scalingFields,
          headerFields: audit.headerFields,
          footerFields: audit.footerFields,
          optionsFields: audit.optionFields,
          tabs: audit.tabButtons,
        },
        // Named apart, because it is the one Help promise this surface does not carry, and it is a product call
        // (ENG-KEY-K005) rather than a witness gap.
        openGap: { printer: audit.printerControls, noteMentionsPrinter: audit.noteMentions.printer },
        tabSwitching: switching,
        tabLabels: audit.tabs,
        legends: audit.legends,
        noteMentions: audit.noteMentions,
        noteText: audit.noteText,
      };
    });

    await scenario("S4", "OK stores the paper and rewrites the @page rule, closes the dialog, and the chord reads the same paper back", async () => {
      await setPaperField(page, "pageSetupSize", "Legal");
      await setPaperField(page, "pageSetupOrientation", "portrait");
      await setPaperField(page, "pageSetupMarginTop", "20");
      await setPaperField(page, "pageSetupMarginRight", "15");
      await setPaperField(page, "pageSetupMarginBottom", "20");
      await setPaperField(page, "pageSetupMarginLeft", "15");
      const paperBefore = await paperState(page);
      const writesBefore = countWrites();
      await clickDialogButton(page, "data-dialog-ok");
      // The other stale reading this row was hiding behind S3. OK is apply-and-close here: Help p.111 reserves the
      // keep-open behaviour for Apply ("Apply: Click to see your selections without closing this dialog box"), the
      // shell sets keepOpen from the submitter (workspace-desktop-shell.ts:4428), and the host reopens the dialog
      // only on that path (main.ts:6367 - "reopening here undid OK ... which is why OK looked ineffective"). This
      // scenario waited for a reopened dialog because it was written against the product before that fix landed.
      assert(await waitClosed(page), "OK left the Page Setup dialog open; Apply is the button that keeps it open");
      const paperAfter = await paperState(page);
      assert(paperAfter.keys.length >= 1, "OK wrote no page-setup record to storage");
      const stored = JSON.parse(paperAfter.keys[0].raw);
      assert(stored.size === "Legal" && stored.orientation === "portrait", `stored paper is ${paperAfter.keys[0].raw}`);
      assert([stored.margins.top, stored.margins.right, stored.margins.bottom, stored.margins.left].join("/") === "20/15/20/15", `stored margins are ${JSON.stringify(stored.margins)}`);
      assert(paperAfter.stylePresent, "no @page style element in document.head after OK");
      assert(/size:\s*Legal\s*portrait/.test(paperAfter.css), `injected rule: ${JSON.stringify(paperAfter.css)}`);
      assert(/margin:\s*20mm 15mm 20mm 15mm/.test(paperAfter.css), `injected margins: ${JSON.stringify(paperAfter.css)}`);
      // The paper contract is browser-local: no server route may be written by a Page Setup OK.
      const writesAfter = countWrites();
      assert(writesAfter === writesBefore, `OK issued ${writesAfter - writesBefore} API write(s); page setup is browser-local`);
      storedKeyAtOk = paperAfter.keys[0].key;
      // The stored paper is read back the way Help returns to it - through the menu row - rather than through a
      // dialog the product has already closed.
      await openByChord(page, "u");
      const state = await waitDialogOpen(page, "Page Setup dialog raised by Alt-F, U after OK");
      assert(state.size === "Legal", `the reopened dialog shows size ${JSON.stringify(state.size)}`);
      assert(state.orientation === "portrait", `the reopened dialog shows orientation ${JSON.stringify(state.orientation)}`);
      assert(state.margins.map((margin) => margin.value).join("/") === "20/15/20/15", `the reopened margins are ${JSON.stringify(state.margins)}`);
      await capture(page, "s4-ok-writes-page-rule");
      return {
        key: paperAfter.keys[0].key,
        stored: paperAfter.keys[0].raw,
        cssBefore: paperBefore.css,
        cssAfter: paperAfter.css,
        closedAfterOk: true,
        reopened: { size: state.size, orientation: state.orientation, margins: state.margins.map((m) => m.value).join("/") },
        apiWrites: [writesBefore, writesAfter],
        note: state.note,
      };
    });

    await scenario("S5", "A reload keeps the stored paper and re-injects the same rule without the user opening the dialog", async () => {
      await closeDialog(page);
      await page.navigate(`${baseUrl}/app?view=live`, null, "reload onto the same project");
      const opened = await backInsideProject(page, ENTRY_PROJECT);
      reentryLog.push({ at: "S5-reload", id: opened.id, unopenable: opened.unopenable });
      const paper = await paperState(page);
      assert(paper.stylePresent, "no @page style element after the reload - the stored paper was not re-applied");
      assert(/size:\s*Legal\s*portrait/.test(paper.css), `the reloaded rule is ${JSON.stringify(paper.css)}`);
      assert(/margin:\s*20mm 15mm 20mm 15mm/.test(paper.css), `the reloaded margins are ${JSON.stringify(paper.css)}`);
      assert(paper.keys.some((entry) => entry.raw.includes('"Legal"')), `stored keys after reload: ${JSON.stringify(paper.keys)}`);
      // The restored rule must belong to the record OK wrote, not to a default that reassembled alike.
      assert(storedKeyAtOk, "S4 stored no page-setup key to follow through the reload");
      assert(paper.keys.some((entry) => entry.key === storedKeyAtOk), `the reload reads a different record than OK wrote (${storedKeyAtOk}): ${JSON.stringify(paper.keys.map((entry) => entry.key))}`);
      assert(storedKeyAtOk.endsWith(`:${opened.id}`), `the reload mounted project ${JSON.stringify(opened.id)} but the stored paper belongs to ${storedKeyAtOk}`);
      await capture(page, "s5-after-reload");
      // Re-open through the chord, so the restored values are read back through Help's own path.
      await openByChord(page, "u");
      const state = await waitDialogOpen(page, "Page Setup dialog raised by Alt-F, U after the reload");
      assert(state.size === "Legal" && state.orientation === "portrait", `the reloaded dialog offers ${state.size} ${state.orientation}`);
      assert(state.margins.map((margin) => margin.value).join("/") === "20/15/20/15", `the reloaded margins are ${JSON.stringify(state.margins)}`);
      await closeDialog(page);
      return {
        project: opened.id,
        reachedBy: opened.reachedBy,
        surface: opened.state,
        settle: opened.settle,
        storedKey: storedKeyAtOk,
        unopenableProjects: opened.unopenable,
        cssAfterReload: paper.css,
        reopened: { size: state.size, orientation: state.orientation, margins: state.margins.map((m) => m.value).join("/") },
      };
    });

    await scenario("S6", "Cancel stores nothing and leaves the printed page alone", async () => {
      await openByMenu(page);
      const before = await paperState(page);
      await setPaperField(page, "pageSetupSize", "A3");
      await setPaperField(page, "pageSetupMarginTop", "40");
      await clickDialogButton(page, "data-dialog-cancel");
      for (let attempt = 0; attempt < 40 && (await dialogState(page)).open; attempt += 1) await sleep(150);
      assert(!(await dialogState(page)).open, "Cancel did not close the dialog");
      const after = await paperState(page);
      assert(after.keys.map((entry) => entry.raw).join("|") === before.keys.map((entry) => entry.raw).join("|"), `Cancel changed storage: ${JSON.stringify(after.keys)}`);
      assert(after.css === before.css, `Cancel changed the print rule: ${JSON.stringify(before.css)} -> ${JSON.stringify(after.css)}`);
      await capture(page, "s6-cancel");
      return { attempted: { size: "A3", top: "40" }, css: after.css, keys: after.keys.length };
    });

    await scenario("S7", "Default restores Help's shipped paper through the same rule", async () => {
      await openByMenu(page);
      const before = await paperState(page);
      assert(/Legal/.test(before.css ?? ""), `the dialog did not open on the applied paper: ${JSON.stringify(before.css)}`);
      await clickDialogButton(page, "data-dialog-default");
      const state = await waitReopened(page);
      const after = await paperState(page);
      assert(state.size === "A4", `Default left the paper size at ${JSON.stringify(state.size)}`);
      assert(state.orientation === "landscape", `Default left the orientation at ${JSON.stringify(state.orientation)}`);
      assert(state.margins.map((margin) => margin.value).join("/") === "10/10/10/10", `Default left the margins at ${JSON.stringify(state.margins)}`);
      assert(/size:\s*A4\s*landscape/.test(after.css), `the rule after Default is ${JSON.stringify(after.css)}`);
      assert(/margin:\s*10mm 10mm 10mm 10mm/.test(after.css), `the margins after Default are ${JSON.stringify(after.css)}`);
      await capture(page, "s7-default");
      await closeDialog(page);
      return { cssBefore: before.css, cssAfter: after.css, restored: { size: state.size, orientation: state.orientation }, stored: after.keys[0]?.raw };
    });

    await scenario("S8", "Alt-F, S / V / P all dispatch the browser's print pass, and no CUBI dialog is raised", async () => {
      // window.print is replaced with a counter: a headless browser cannot show a print sheet, and the
      // claim this scenario supports is only that the row reaches the print path (main.ts handles
      // file.print with window.print()). Nothing here claims a printer was chosen.
      const installed = await page.evaluate(`(() => {
        window.__cubiPrintProbe = { calls: 0, at: [] };
        const native = window.print.bind(window);
        window.nativePrintKept = typeof native === "function";
        window.print = () => {
          window.__cubiPrintProbe.calls += 1;
          window.__cubiPrintProbe.at.push(new Date().toISOString());
        };
        return { replaced: typeof window.print === "function", native: window.nativePrintKept };
      })()`);
      assert(installed.replaced, `print probe could not be installed: ${JSON.stringify(installed)}`);
      const results = {};
      for (const key of ["s", "v", "p"]) {
        const before = await page.evaluate('window.__cubiPrintProbe.calls');
        await openByChord(page, key);
        let fired = before;
        for (let waited = 0; waited < 6000; waited += 200) {
          fired = await page.evaluate('window.__cubiPrintProbe.calls');
          if (fired > before) break;
          await sleep(200);
        }
        const openDialogs = await page.evaluate(`(() => [...document.querySelectorAll("dialog")].filter((d) => d.open).map((d) => d.getAttribute("data-desktop-dialog") ?? "anonymous"))()`);
        results[key] = { before, after: fired, openDialogs };
        assert(fired === before + 1, `Alt+F, ${key.toUpperCase()} changed the print counter ${before} -> ${fired}`);
        assert(openDialogs.length === 0, `Alt+F, ${key.toUpperCase()} raised an in-app surface: ${JSON.stringify(openDialogs)}`);
        await sleep(400);
      }
      const probe = await page.evaluate('JSON.stringify(window.__cubiPrintProbe)');
      await capture(page, "s8-print-rows");
      return { results, probe: JSON.parse(probe), confirmPrompts: confirmPrompts.length };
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
