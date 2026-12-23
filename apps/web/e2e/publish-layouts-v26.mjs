#!/usr/bin/env node
/**
 * Version 26 Tools > Publish > Activity Layouts / Tracking Layouts acceptance (CB-27, matrix rows
 * ENG-KEY-K104 and ENG-KEY-K105).
 *
 * Help v26 "Using Hot Keys" (printed p.16) puts Activity Layouts on Alt-T, P, A and Tracking Layouts on
 * Alt-T, P, T, and its action table says those rows "Opens the Select Activity Layouts to Publish dialog
 * box" and the tracking twin (pages.txt:3899, 3906). Both matrix rows were swept on 2026-12-01 as
 * BLOCKED, "the manager dialog Help's row opens does not exist" - a claim this file either falsifies or
 * confirms in a live browser on the built bundle.
 *
 * What each scenario insists on:
 *  - the model: the Publish flyout carries Help's rows with child letters, and its two layout rows are
 *    commands that open registers rather than announcements;
 *  - the keys: every open is a real CDP key event, never a click, because the claim is about the shell's
 *    chord router;
 *  - the register: the dialog's rows are the stored layouts read back from `/p6/layouts/{scope}/activity`
 *    and `/p6/tracking-layouts`, with Help's own columns - one column for activities, and the Display Type
 *    column that "displays only for tracking layouts";
 *  - the consequence: Select produces bytes. The button is pressed with real CDP pointer events, because the
 *    publish is a browser download and Chrome only honours repeated ones from an activated page. The file is
 *    whatever the browser actually saved into the run's download folder, its headings are the layout's own
 *    visible columns in the layout's own order, its rows are the project's full read model whatever the grid
 *    filters, and neither register is written by publishing or by sorting.
 *
 * What this file deliberately does NOT claim. Help's parent letter for Publish is P, and CUBI binds P to
 * Tools > Reports (the collision is in Help itself, recorded on ENG-KEY-K102); U is not free either, because
 * the shell answers it to Tools > Update Progress, which Help binds at Alt+T, U. So the parent letter is read
 * from the live row at every open rather than written into this file - the first run hardcoded what a source
 * comment claimed and pressed U, which ran Update Progress and closed the menu - and the run records the
 * letter it actually used. Help's literal Alt-T, P, A is measured and recorded instead of asserted, so the
 * register keeps its divergence note rather than being quietly satisfied. Help's "specify a location for the
 * new files and type a filename" step has no browser equivalent either; the download folder is the location.
 * Both stay proposals for the owner, not flips of K104/K105.
 *
 * One more lesson the file carries so it is not repeated: S4b proves the published file ignores the view, so
 * it must first narrow the view. The second run typed "1" and the grid stayed at 14/14 - correct behaviour,
 * because the search haystack is id + code + name + WBS + every cell value (workspace-filter-sort.ts:19-27)
 * and every row contains a "1" somewhere. The term is now derived from the painted names and the narrowing is
 * asserted, so the scenario can only pass on a view that is genuinely smaller than the project.
 *
 * Run 3 then read the wrong bytes. Pinning the download folder to this run's artifacts also pins it as the
 * folder Chrome uses for its own background component downloads, and an 883 KB CRX blob named "downloads.htm"
 * landed there a second after the snapshot, which a plain directory diff happily returned as the publish. The
 * file a publish produced is therefore identified by the dialog's own note - which names the file and its
 * rows x columns - and bytes are accepted only once they post-date the click, have held their size for a poll
 * and contain a table. The note's counts are then cross-checked against the parsed file, so a disagreement is
 * reported instead of published over. Run 4 then showed why the announcement is counted rather than keyed by
 * name: publishing the same layout twice in a session is the point of S4b, and the note legitimately carries
 * two identical entries - "Classic-Schedule-Layout.publish.html (14 × 8)" twice - so the new write is the
 * growth in that list, and the ten-write cap in main.ts is treated as a harness error instead of a silent
 * ceiling.
 *
 * Run 5 lost the second publish's bytes and the reason was found in the browser's own events: the harness had
 * pressed Select with `element.click()`, and Chrome starts only one automatic download for a page that has no
 * user activation. That is a browser policy, not a product defect, so Select is now aimed with real CDP
 * pointer events - the gesture a user makes - and the run records Chrome's download events beside each write.
 * Run 6 then showed the remaining hazard is the harness's own reading order: the second publish of one layout
 * reuses the same path (Chrome rewrote `Classic-Schedule-Layout.publish.html` and reported it completed), and
 * the "before" timestamps were being captured after the click, so a write that had already landed looked like
 * a stale leftover. The before-state is now read before the click, and every collected snapshot is archived
 * under its scenario tag and deleted from the browser's folder, so each later publish has to create a file
 * again and the ordering claim is `wroteAt >= clickAt` rather than a timestamp compared with itself.
 *
 * Usage (against a preview running the bundles this checkout builds):
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4216 node e2e/publish-layouts-v26.mjs
 */

import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, unlinkSync, writeFileSync } from "node:fs";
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
const outDir = join(artifactsDir, "publish-layouts-v26");
const downloadDir = join(artifactsDir, "publish-layouts-v26-downloads");
// The whole directory belongs to this run. Clearing only the JSON let files from an earlier run sit next to
// a new record, and a snapshot downloaded by an older bundle would then be quoted as this head's evidence.
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });
rmSync(downloadDir, { recursive: true, force: true });
mkdirSync(downloadDir, { recursive: true });
// Each collected snapshot is moved out of the folder the browser writes into and into the artifact tree, so
// the next publish has to create a file again instead of overwriting one in place - the only trace of an
// overwrite is a timestamp, and run 6 proved a timestamp can be read at the wrong moment.
const downloadArchiveDir = join(outDir, "downloads");
mkdirSync(downloadArchiveDir, { recursive: true });

// Which bytes the browser was served is a fact the artifact has to carry. This witness only proves publish
// behaviour on the code that is actually running, so the served bundles are hashed against the checkout's
// build output and the fingerprint goes into the JSON.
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

const ENTRY_PROJECT = "preview-rps-01";
const LAYOUTS_ROUTE = `/api/projects/${ENTRY_PROJECT}/p6/layouts`;
const TRACKING_ROUTE = `/api/projects/${ENTRY_PROJECT}/p6/tracking-layouts`;
const ACTIVITY_DIALOG = 'dialog[data-desktop-dialog="publish-activity-layouts"]';
const TRACKING_DIALOG = 'dialog[data-desktop-dialog="publish-tracking-layouts"]';
const suffix = String(testedCodeSha ?? "head").replace(/[^a-z0-9]/gi, "").slice(0, 7).toUpperCase();
const runTag = (process.env.CUBI_RUN_TAG || String(Date.now()).slice(-5)).replace(/[^A-Z0-9]/gi, "").toUpperCase();
// Two tracking layouts, not one: Help's sort is proved by an order that moves, and a single Display Type
// value has nothing to reorder. The names carry the head and the run so a second run cannot collide.
const TABLE_LAYOUT_NAME = `CB27 Publish Table ${suffix}${runTag}`;
const BAR_LAYOUT_NAME = `CB27 Publish Bar ${suffix}${runTag}`;

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiCalls = [];
const confirmPrompts = [];
const downloads = [];
// Chrome's own account of the downloads it accepted, so "the note grew but the folder did not" can be read as
// a suppressed download rather than a missing file.
const downloadEvents = [];
const scenarios = [];
const screenshots = [];
const framesMissing = [];
const keyLog = [];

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

let pageRef = null;
let shotIndex = 0;
async function capture(name) {
  shotIndex += 1;
  const file = `publish-layouts-v26/${String(shotIndex).padStart(2, "0")}-${name}.png`;
  const wrote = await pageRef.screenshot(file).then(() => existsSync(join(artifactsDir, file))).catch(() => false);
  if (wrote) screenshots.push(file);
  else framesMissing.push(file);
  return file;
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
    await capture(id);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    await capture(id);
    throw error;
  }
}

/** Requests that left the page, so "the register was not written" is a statement about the wire. */
function writeCallsSince(index) {
  return apiCalls
    .slice(index)
    .filter((call) => call.kind === "request" && ["POST", "PUT", "PATCH", "DELETE"].includes(call.method) && call.url.includes("/p6/"))
    .map((call) => `${call.method} ${call.url}`);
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

/** A real key event through CDP; `modifiers` is CDP's bitmask (Alt 1, Ctrl 2, Meta 4, Shift 8). */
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

async function menuState(page) {
  return page.evaluate(`(() => {
    const readRow = (row) => ({
      id: row.getAttribute("data-desktop-item") || row.getAttribute("data-desktop-submenu-trigger"),
      access: row.getAttribute("data-desktop-item-access") || null,
      command: row.getAttribute("data-desktop-command") || null,
      submenu: row.getAttribute("data-desktop-submenu-trigger") || null,
      disabled: row.hasAttribute("disabled"),
      label: (row.querySelector(".cp-menubar-item-label")?.textContent || row.textContent || "").trim().slice(0, 40),
    });
    const levelRows = (level) => [...level.querySelectorAll("button[data-desktop-item], button[data-desktop-submenu-trigger]")]
      .filter((row) => row.closest("[data-desktop-popup], [data-desktop-submenu-popup]") === level)
      .map(readRow);
    const toolsTrigger = document.querySelector('[data-desktop-menu="tools"]');
    const toolsEl = document.querySelector('[data-desktop-popup="tools"]');
    return {
      tools: toolsEl ? { hidden: toolsEl.hidden, expanded: toolsTrigger?.getAttribute("aria-expanded") === "true", items: levelRows(toolsEl) } : null,
      flyouts: [...document.querySelectorAll("[data-desktop-submenu-popup]")]
        .map((popup) => ({ key: popup.getAttribute("data-desktop-submenu-popup"), hidden: popup.hidden, items: levelRows(popup) })),
      openDialogs: [...document.querySelectorAll("dialog[data-desktop-dialog]")].filter((dialog) => dialog.open).map((dialog) => dialog.getAttribute("data-desktop-dialog")),
    };
  })()`);
}

function visibleFlyouts(state) {
  return state.flyouts.filter((entry) => !entry.hidden);
}

function summarizeState(state) {
  return {
    toolsOpen: Boolean(state.tools && !state.tools.hidden && state.tools.expanded),
    flyouts: visibleFlyouts(state).map((flyout) => `${flyout.key}(${flyout.items.length})`),
    openDialogs: state.openDialogs,
  };
}

async function sendChord(page, label, keys) {
  const focused = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"]');
    if (!trigger) return "no menubar trigger";
    trigger.focus();
    return document.activeElement === trigger ? "menubar trigger" : "focus refused";
  })()`);
  assert(focused === "menubar trigger", `could not focus the shell for ${label}: ${focused}`);
  const steps = [];
  for (const entry of keys) {
    // A step may be a resolver instead of a fixed key, so a letter the shell advertises is read from
    // the live row rather than copied from a comment.
    const key = typeof entry === "function" ? await entry(page) : entry;
    const before = summarizeState(await menuState(page));
    await pressKey(page, key);
    await sleep(320);
    const after = summarizeState(await menuState(page));
    steps.push({ sent: key.modifiers ? `Alt+${key.key.toUpperCase()}` : key.key, ...after });
    keyLog.push({ label, step: steps.length, sent: steps[steps.length - 1].sent, before, after });
  }
  return steps;
}

/** The letter the Publish row currently advertises, resolved inside an open Tools menu. */
let publishParentLetter = null;
async function publishParentKey(page) {
  const state = await menuState(page);
  const parent = state.tools?.items.find((item) => item.id === "tools.publish");
  assert(parent?.access && /^[a-z]$/.test(parent.access),
    `Tools > Publish advertises no usable access letter: ${JSON.stringify(parent)}`);
  assert(!state.tools.items.some((item) => item.id !== "tools.publish" && item.access === parent.access),
    `another Tools row shares Publish's letter ${parent.access}: ${JSON.stringify(state.tools.items.map((i) => `${i.id}=${i.access}`))}`);
  publishParentLetter = parent.access;
  return letterKey(parent.access);
}

async function resetSurface(page) {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const state = await menuState(page);
    if (!state.openDialogs.length && !visibleFlyouts(state).length && !(state.tools && !state.tools.hidden && state.tools.expanded)) return state;
    await pressKey(page, ESCAPE);
    await sleep(260);
  }
  const left = await menuState(page);
  if (left.openDialogs.length) {
    await page.evaluate(`(() => {
      const dialog = [...document.querySelectorAll("dialog[data-desktop-dialog]")].find((item) => item.open);
      if (!dialog) return false;
      const cancel = dialog.querySelector("[data-dialog-cancel]");
      if (cancel) cancel.click();
      else dialog.close();
      return true;
    })()`);
    await sleep(320);
  }
  return menuState(page);
}

/** A stable digest without node crypto in the page - enough to prove a stored document did not move. */
async function installDigest(page) {
  await page.evaluate(`(() => {
    window.cubiDigest = (value) => {
      const text = JSON.stringify(value);
      let hash = 0;
      for (let index = 0; index < text.length; index += 1) hash = ((hash << 5) - hash + text.charCodeAt(index)) | 0;
      return String(hash);
    };
    return typeof window.cubiDigest === "function";
  })()`);
}

/**
 * The registers as the server holds them, read in the page's own session. Every DOM claim below is measured
 * against this, so "the dialog matches the store" is a statement about the product rather than about what
 * the harness typed into it.
 */
async function serverRegisters(page) {
  return page.evaluate(`(async () => {
    const read = async (url) => {
      const response = await fetch(url, { credentials: "same-origin", headers: { accept: "application/json" } });
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    };
    const ordered = (columns) => (columns ?? []).filter((column) => column.visible)
      .sort((left, right) => left.order - right.order)
      .map((column) => ({ id: column.field_id, label: column.label ?? null, order: column.order }));
    const [project, user, list] = await Promise.all([
      read("${LAYOUTS_ROUTE}/project/activity"),
      read("${LAYOUTS_ROUTE}/user/activity"),
      read("${TRACKING_ROUTE}?limit=500"),
    ]);
    return {
      project: {
        status: project.status,
        layoutName: project.body?.metadata?.layoutName ?? null,
        revision: project.body?.revision ?? null,
        columns: project.body?.columns ?? null,
        columnsDigest: project.body ? window.cubiDigest(project.body.columns) : null,
        visibleColumns: ordered(project.body?.columns),
        hiddenColumns: (project.body?.columns ?? []).filter((column) => !column.visible).map((column) => column.field_id),
      },
      user: { status: user.status, layoutName: user.body?.metadata?.layoutName ?? null },
      tracking: {
        status: list.status,
        items: (list.body?.layouts ?? []).map((entry) => ({
          layout_id: entry.layout_id, name: entry.name, kind: entry.kind, available_to: entry.available_to, revision: entry.revision,
        })),
      },
    };
  })()`, { awaitPromise: true });
}

/** The stored document for one tracking layout, with the columns in the layout's own order. */
async function serverTrackingDocument(page, layoutId) {
  return page.evaluate(`(async () => {
    const response = await fetch("${TRACKING_ROUTE}/" + ${JSON.stringify(layoutId)}, { credentials: "same-origin", headers: { accept: "application/json" } });
    const body = await response.json().catch(() => null);
    const layout = body?.layout ?? null;
    const ordered = (pane) => (pane?.columns ?? []).filter((column) => column.visible)
      .sort((left, right) => left.order - right.order)
      .map((column) => ({ id: column.field_id, label: column.label ?? null }));
    return {
      status: response.status,
      revision: layout?.revision ?? null,
      digest: layout ? window.cubiDigest([layout.top, layout.bottom]) : null,
      panes: [layout?.top, layout?.bottom].map((pane) => pane
        ? { pane: pane.pane, visible: Boolean(pane.visible), columns: ordered(pane), hidden: (pane.columns ?? []).filter((column) => !column.visible).map((column) => column.field_id) }
        : null),
    };
  })()`, { awaitPromise: true });
}

/** The grid's own view of the project: counts, painted ids and the cells a name column would show. */
async function gridView(page) {
  return page.evaluate(`(() => {
    const counts = document.querySelector("[data-activity-counts]");
    const rows = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")];
    const headerCells = [...document.querySelectorAll("#cp-activity-grid thead th")].map((th) => th.textContent.trim());
    const nameIndex = headerCells.findIndex((text) => /activity name|^name$/i.test(text));
    return {
      total: Number(counts?.getAttribute("data-count-total") ?? -1),
      filterMatched: Number(counts?.getAttribute("data-count-filter") ?? -1),
      searchMatched: Number(counts?.getAttribute("data-count-search") ?? -1),
      visible: Number(counts?.getAttribute("data-count-visible") ?? -1),
      paintedRows: rows.length,
      ids: rows.map((row) => row.getAttribute("data-activity-id")),
      names: nameIndex >= 0
        ? rows.map((row) => (row.cells[nameIndex]?.textContent || "").trim())
        // No titled name column in the header: the second cell is the one the layout puts beside the ID,
        // recorded as-is so the evidence says which cell it compared.
        : rows.map((row) => (row.cells[1]?.textContent || "").trim()),
      headerCells,
    };
  })()`);
}

/** The register as the dialog renders it, waited out through the host's read. */
async function readRegister(page, dialogSelector) {
  return page.evaluate(`(() => {
    // Resolved fresh every call: each host action re-renders the shell and replaces the dialog node a
    // caller captured earlier, so a held node would keep reporting the pre-read markup.
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    const rows = [...(dialog?.querySelectorAll("[data-publish-layout-row]") ?? [])];
    return {
      present: Boolean(dialog),
      open: Boolean(dialog?.open),
      headers: [...(dialog?.querySelectorAll(".cp-register-table thead th") ?? [])].map((th) => th.textContent.trim()),
      rows: rows.map((row) => row.getAttribute("data-publish-layout-row")),
      names: rows.map((row) => (row.cells?.[0]?.textContent || "").trim()),
      displayTypes: rows.map((row) => (row.cells?.[1]?.textContent || "").trim()),
      checked: [...(dialog?.querySelectorAll('input[name="publishLayoutPick"]:checked') ?? [])].map((box) => box.value),
      loading: Boolean(dialog?.querySelector("[data-publish-layouts-loading]")),
      busy: Boolean(dialog?.querySelector("[data-publish-layouts-busy]")),
      empty: Boolean(dialog?.querySelector("[data-publish-layouts-empty]")),
      error: (dialog?.querySelector("[data-publish-layouts-error]")?.textContent || "").trim().slice(0, 160),
      sortDirection: dialog?.querySelector("[data-publish-sort-direction]")?.getAttribute("data-publish-sort-direction") ?? null,
      writtenNote: (dialog?.querySelector("[data-publish-layout-written]")?.textContent || "").trim(),
    };
  })()`);
}

async function waitForRegister(page, dialogSelector, wantIds = [], timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await readRegister(page, dialogSelector);
    if (last.error) break;
    const wanted = wantIds.length ? wantIds : last.rows;
    if (last.open && !last.loading && !last.busy && wanted.every((id) => last.rows.includes(id)) && last.rows.length) break;
    await sleep(220);
  }
  assert(!last.error, `${dialogSelector} opened with an error: ${JSON.stringify(last)}`);
  assert(last.open, `${dialogSelector} is not open: ${JSON.stringify(last)}`);
  assert(!last.loading && !last.busy, `${dialogSelector} never finished its read: ${JSON.stringify(last)}`);
  assert(last.rows.length || last.empty, `${dialogSelector} rendered neither rows nor the empty note: ${JSON.stringify(last)}`);
  return last;
}

/** The file the browser actually wrote, discovered by diffing the download folder. */
/**
 * The file names the dialog itself announces, with the counts beside each one. publishLayoutWrittenNote
 * renders `${fileName} (${rowCount} × ${columnCount})` (apps/web/src/workspace-dialogs.ts:2179-2189), so
 * this is the product's own claim about what Select wrote - used to identify the file rather than guessing
 * from whichever entry appeared in the download folder, and cross-checked against the parsed bytes.
 */
async function announcedFiles(page, dialogSelector) {
  const note = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    return (dialog?.querySelector("[data-publish-layout-written]")?.textContent || "").trim();
  })()`);
  const entries = [];
  for (const match of note.matchAll(/([^\s,()]+\.publish\.html)\s*\((\d+)\s*×\s*(\d+)\)/g)) {
    entries.push({ fileName: match[1], rowCount: Number(match[2]), columnCount: Number(match[3]) });
  }
  return { note, entries };
}

/**
 * Waits for Select to add one announced write to the note. Publishing the same layout twice in one session is
 * normal here (S4 then S4b), and Chrome reuses the file name, so growth in the entry count is the signal and
 * the last entry is this click's write. main.ts keeps only the final ten writes (written.slice(-10)), which
 * would freeze the count, so that ceiling is stated rather than assumed.
 */
async function waitForAnnouncedFile(page, dialogSelector, beforeCount, timeoutMs = 25000) {
  const deadline = Date.now() + timeoutMs;
  let last = { note: "", entries: [] };
  while (Date.now() < deadline) {
    last = await announcedFiles(page, dialogSelector);
    if (last.entries.length > beforeCount) {
      if (last.entries.length >= 10) throw new Error(`the dialog's note is at its ten-write cap, so the new write cannot be counted: "${last.note}"`);
      return last.entries[last.entries.length - 1];
    }
    await sleep(200);
  }
  throw new Error(`the dialog never announced a new snapshot within ${timeoutMs}ms: "${last.note}"`);
}

function mtimeMsOrNull(name) {
  try {
    return statSync(join(downloadDir, name)).mtimeMs;
  } catch {
    return null;
  }
}

function sizeOfOrNull(name) {
  try {
    return statSync(join(downloadDir, name)).size;
  } catch {
    return null;
  }
}

/**
 * Chrome keeps its own numbering for a repeated download name ("Classic-Schedule-Layout (1).publish.html"),
 * while the dialog's note always names the slug publishFileName() produced. Both are the same file for the
 * purposes of this witness, so the expected name is matched exactly first and then as a numbered twin.
 */
function matchesExpected(name, expectedName) {
  if (name === expectedName) return true;
  const dot = expectedName.lastIndexOf(".");
  const stem = dot < 0 ? expectedName : expectedName.slice(0, dot);
  const ext = dot < 0 ? "" : expectedName.slice(dot);
  return new RegExp(`^${escapeRegex(stem)} \\(\\d+\\)${escapeRegex(ext)}$`).test(name);
}

/**
 * The snapshot bytes the dialog just announced. Four hazards this closes, all of them met in the earlier runs:
 * Chrome writes background component downloads into the same folder and they surface as "new files"
 * (`downloads.htm`, an 883 KB CRX blob, was read instead of the snapshot on run 3); a second publish of the
 * same layout reuses the same path, so a directory diff alone never sees it; a file can be listed while it is
 * still being written; and the "before" state has to be captured before the click - run 6 collected it after
 * the browser had already rewritten the file, so the write it was waiting for looked like an untouched
 * leftover. So the caller hands in the mtimes read before it pressed Select plus the name the dialog
 * announced, only a modification strictly after that reading counts, the size must hold still for one poll,
 * and the bytes must look like a snapshot table.
 */
async function waitForNewDownload(beforeMtimes, options = {}) {
  const expectedName = options.expectedName ?? null;
  const sinceMs = (options.sinceMs ?? 0) - 1500;
  const timeoutMs = options.timeoutMs ?? 30000;
  const refused = new Map();
  const sizes = new Map();
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    for (const name of readdirSync(downloadDir)) {
      if (name.endsWith(".crdownload")) continue;
      if (expectedName && !matchesExpected(name, expectedName)) continue;
      const mtime = mtimeMsOrNull(name);
      if (mtime === null) {
        refused.set(name, "vanished between listings");
        continue;
      }
      if (mtime < sinceMs) {
        refused.set(name, `mtime ${new Date(mtime).toISOString()} predates the click`);
        continue;
      }
      const before = beforeMtimes.get(name);
      if (before !== undefined && before !== null && mtime <= before) {
        refused.set(name, `mtime ${new Date(mtime).toISOString()} does not post-date the ${new Date(before).toISOString()} read before the click`);
        continue;
      }
      const size = sizeOfOrNull(name);
      if (!size) {
        refused.set(name, "zero bytes");
        continue;
      }
      if (sizes.get(name) !== size) {
        sizes.set(name, size);
        refused.set(name, `${size} bytes, size still moving`);
        continue;
      }
      const text = readFileSync(join(downloadDir, name), "utf8");
      if (!text.includes("<table")) {
        refused.set(name, "no table in the bytes (Chrome component download, not a snapshot)");
        continue;
      }
      return {
        fileName: name,
        text,
        bytes: Buffer.byteLength(text, "utf8"),
        mtimeMs: mtime,
        refused: [...refused].map(([file, why]) => `${file}: ${why}`),
      };
    }
    await sleep(200);
  }
  const seen = [...refused].map(([file, why]) => `${file} (${why})`).join(", ") || "no candidate name";
  throw new Error(
    `no snapshot named ${expectedName ?? "any"} appeared in ${downloadDir} within ${timeoutMs}ms: ` +
      `folder=${JSON.stringify(readdirSync(downloadDir))}; refused ${seen}; ` +
      `chrome download events so far=${JSON.stringify(downloadEvents.slice(-4))}`,
  );
}

/** Tick a register row through its own checkbox, then wait for the gate Help's Select button reads. */
async function pickLayout(page, dialogSelector, rowId, picked = true) {
  const dispatch = await page.evaluate(`(() => {
    const box = document.querySelector(${JSON.stringify(dialogSelector)} + ' [data-publish-layout-row="' + ${JSON.stringify(rowId)} + '"] input[name="publishLayoutPick"]');
    if (!box) return "no checkbox";
    if (box.checked !== ${picked ? "true" : "false"}) {
      box.checked = ${picked ? "true" : "false"};
      box.dispatchEvent(new Event("change", { bubbles: true }));
    }
    return "dispatched";
  })()`);
  assert(dispatch === "dispatched", `could not tick ${rowId} in ${dialogSelector}: ${dispatch}`);
  let gate = null;
  for (let round = 0; round < 50; round += 1) {
    gate = await readRegister(page, dialogSelector);
    const enabled = await page.evaluate(`(() => {
      const select = document.querySelector(${JSON.stringify(dialogSelector)} + ' button[value="select"]');
      return { exists: Boolean(select), disabled: Boolean(select?.hasAttribute("disabled")) };
    })()`);
    if (gate.checked.includes(rowId) === picked && !enabled.disabled) return { ...gate, enabled };
    if (!enabled.exists) break;
    await sleep(200);
  }
  throw new Error(`ASSERTION_FAILED: Select stayed unavailable after ${picked ? "ticking" : "unticking"} ${rowId}: ${JSON.stringify(gate)}`);
}

/**
 * Press Select with a real pointer click. `element.click()` carries no user activation, and Chrome's
 * automatic-download policy lets a page start one such download and suppresses the rest - which is what runs
 * 3-5 hit: every announced write grew the dialog's note, but only the first file landed. The product's own
 * trigger is an anchor click (workspace-publish-layouts.ts:339-353), so the honest way to drive it is the
 * gesture a user makes. The gate is read first so a disabled control still fails as a disabled control.
 */
async function pressSelect(page, dialogSelector) {
  const target = `${dialogSelector} button[value="select"]`;
  const gate = await page.evaluate(`(() => {
    const select = document.querySelector(${JSON.stringify(target)});
    if (!select) return { exists: false, disabled: false, width: 0, height: 0, hit: null };
    // A CDP pointer event is aimed at viewport coordinates, so the button has to be inside the viewport
    // before its centre is measured.
    select.scrollIntoView({ block: "center", inline: "center" });
    const rect = select.getBoundingClientRect();
    const center = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
    return {
      exists: true,
      disabled: select.hasAttribute("disabled"),
      width: rect.width,
      height: rect.height,
      hit: center === select || select.contains(center) ? "select" : (center?.tagName || "nothing"),
    };
  })()`);
  assert(gate.exists, "the Select button was missing from the dialog");
  assert(!gate.disabled, "the Select button was disabled at click time");
  assert(gate.width > 0 && gate.height > 0, `the Select button has no painted box to aim a real click at: ${JSON.stringify(gate)}`);
  assert(gate.hit === "select", `something else sits over the Select button at its center: ${gate.hit}`);
  await page.realClick(target);
}

/**
 * Move a collected snapshot out of the browser's download folder and into the artifact tree under a tag.
 * Without this, two publishes of one layout are separated only by a timestamp, and run 6 showed how easily
 * that timestamp is misread. The archived copy is what the run keeps as evidence; the folder is left with
 * whatever Chrome drops into it for other reasons.
 */
function archiveSnapshot(file, tag) {
  const source = join(downloadDir, file.fileName);
  const kept = join(downloadArchiveDir, `${tag}-${file.fileName}`);
  copyFileSync(source, kept);
  let removed = false;
  try {
    unlinkSync(source);
    removed = !existsSync(source);
  } catch {
    removed = false;
  }
  return { archivedTo: `publish-layouts-v26/downloads/${tag}-${file.fileName}`, removedFromDownloadFolder: removed };
}

/**
 * Clicks Select and returns the bytes the dialog announced, together with the counts the dialog claimed beside
 * that name. Every publish in this witness goes through here so the file identity always comes from the
 * product's own note rather than from whichever entry the download folder happened to show first, and so the
 * "before" state is always read before the browser is given the click.
 */
async function selectAndCollect(page, dialogSelector, tag) {
  const { entries, note: noteBefore } = await announcedFiles(page, dialogSelector);
  const beforeMtimes = new Map(readdirSync(downloadDir).map((name) => [name, mtimeMsOrNull(name)]));
  const eventsBefore = downloadEvents.length;
  const sinceMs = Date.now();
  await pressSelect(page, dialogSelector);
  const claim = await waitForAnnouncedFile(page, dialogSelector, entries.length);
  const file = await waitForNewDownload(beforeMtimes, { expectedName: claim.fileName, sinceMs });
  const settled = await announcedFiles(page, dialogSelector);
  const archive = archiveSnapshot(file, tag);
  return {
    ...file,
    claimedRows: claim.rowCount,
    claimedColumns: claim.columnCount,
    noteBefore,
    noteAfter: settled.note,
    writeCount: settled.entries.length,
    clickAt: new Date(sinceMs).toISOString(),
    wroteAt: new Date(file.mtimeMs).toISOString(),
    ...archive,
    chromeEvents: downloadEvents.slice(eventsBefore).map((event) => `${event.method}:${event.suggestedFilename ?? "?"}:${event.state ?? "?"}`),
  };
}

/** One snapshot row per `<tr>` that carries cells; the header row is `<th>` only, so it drops out. */
function snapshotBodyRows(text) {
  return [...text.matchAll(/<tr>(?:(?!<th>).)*?<\/tr>/gs)]
    .map((match) => [...match[0].matchAll(/<td>(.*?)<\/td>/gs)].map((cell) => cell[1]));
}

function snapshotHeadings(text) {
  return [...text.matchAll(/<th>(.*?)<\/th>/gs)].map((match) => match[1]);
}

function snapshotSections(text) {
  return [...text.matchAll(/<section class="publish-pane"><h2>([^<]*)<\/h2>/g)].map((match) => match[1]);
}

/** The heading the product prints for a stored column: its label, else the field id it stores. */
function expectedHeadings(columns) {
  return columns.map((column) => (column.label && column.label.trim()) || column.id);
}

function escapeRegex(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * A quick-search term that actually narrows the painted grid. searchableText() (apps/web/src/
 * workspace-filter-sort.ts:19-27) folds the id, code, name, WBS id and every cell value into one
 * lower-cased haystack, and the query is token-AND, so a lone digit matches every row: the first
 * CB-27 run typed "1" and the view stayed at 14/14 for the correct reason. This walks the names the
 * grid really showed and keeps a word that belongs to exactly one of them, so the narrowing S4b
 * depends on is measured rather than assumed.
 */
function discriminatingToken(names) {
  const words = (value) => String(value).toLocaleLowerCase().split(/[^\p{L}\p{N}]+/u).filter((word) => word.length >= 4);
  const seen = new Map();
  for (const name of names) {
    for (const word of new Set(words(name))) seen.set(word, (seen.get(word) ?? 0) + 1);
  }
  const own = words(names[0] ?? "");
  const unique = own.find((word) => seen.get(word) === 1);
  return unique ?? String(names[0] ?? "").trim();
}

/**
 * The stored document is `newLayoutDocument`'s shape; the server assigns id, revision and owner. Rules read
 * from the contract module rather than guessed: a column list whose `order` is not contiguous from 0 is
 * refused (`TRACKING_LAYOUT_COLUMNS_NOT_NORMALIZED`), the top pane has to match the kind
 * (`KIND_TOP_PANE`: project-table -> table, project-bar-chart -> bar-chart), and a bottom pane may
 * genuinely be "hidden" (tracking_layout.py:75-88, 462-481, 565-576).
 */
function trackingSeed(name, kind, pane) {
  const column = (fieldId, label, order, alignment, visible = true) => ({
    field_id: fieldId, visible, order, label, width: 120, alignment, pinned: false, frozen: false,
  });
  const top = {
    pane,
    visible: true,
    show_left_columns: true,
    columns: [
      column("activity.id", "Activity ID", 0, "start"),
      column("activity.name", "Activity Name", 1, "start"),
      column("activity.total_float", "Total Float", 2, "end"),
      // No stored label on purpose: the layout has a column its author never titled, and the snapshot has
      // to head it with the field id rather than invent a title.
      column("activity.unlabelled_probe", null, 3, "start"),
      // And a hidden one, which must not reach the published page at all.
      column("activity.hidden_probe", "Never published", 4, "start", false),
    ],
    bars: [],
    timescale_fields: [],
    profile: null,
  };
  const bottom = {
    pane: "hidden", visible: false, show_left_columns: true, columns: [], bars: [], timescale_fields: [], profile: null,
  };
  return {
    schema_version: "p6-tracking-layout.v1",
    name,
    kind,
    available_to: "current-user",
    shared_user_id: null,
    top,
    bottom,
    visibility_expand: "highest",
    group_sort: { standard: "none", sort: "start", direction: "asc" },
    timescale: { major: "month", minor: "week", date_format: "yyyy-MM-dd" },
    filter: { combinator: "all", rows: [] },
    notes: "seeded by e2e/publish-layouts-v26.mjs for the K105 register",
  };
}

async function seedTrackingLayouts(page) {
  const seeded = [];
  for (const [name, kind, pane] of [[TABLE_LAYOUT_NAME, "project-table", "table"], [BAR_LAYOUT_NAME, "project-bar-chart", "bar-chart"]]) {
    const result = await page.evaluate(`(async () => {
      const response = await fetch("${TRACKING_ROUTE}", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", accept: "application/json" },
        body: JSON.stringify(${JSON.stringify(trackingSeed(name, kind, pane))}),
      });
      const body = await response.json().catch(() => null);
      return { status: response.status, id: body?.layout?.layout_id ?? null, code: body?.code ?? body?.detail ?? null };
    })()`, { awaitPromise: true });
    assert(result.status === 201 && result.id, `seed POST ${TRACKING_ROUTE} for "${name}" answered ${result.status} ${JSON.stringify(result)}`);
    seeded.push({ name, kind, layoutId: result.id });
  }
  return seeded;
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
  // The boot comes first: a browser against a port nobody is listening on is the failure these files carried in
  // CI, and the health check below is the first request that needs the runtime.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health)}`);
  await verifyServedBundles();
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  pageRef = page;
  await page.initialize();
  await page.cdp.send("Page.setDownloadBehavior", { behavior: "allow", downloadPath: downloadDir }).catch(async () => {
    await page.cdp.send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: downloadDir, eventsEnabled: true });
  });
  // Ask for the download events too. Older builds of the page-level command ignore the flag and newer ones
  // report; either way the absence of events is not evidence, but their presence tells the run which
  // publishes the browser actually accepted.
  await page.cdp
    .send("Page.setDownloadBehavior", { behavior: "allow", downloadPath: downloadDir, eventsEnabled: true })
    .catch(() => undefined);
  for (const method of ["Page.downloadWillBegin", "Page.downloadProgress", "Browser.downloadWillBegin", "Browser.downloadProgress"]) {
    page.cdp.on(method, (params) => {
      downloadEvents.push({
        method,
        at: new Date().toISOString(),
        suggestedFilename: params.suggestedFilename ?? null,
        state: params.state ?? null,
        guid: params.guid ?? null,
      });
    });
  }
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Page.javascriptDialogOpening", (params) => {
    confirmPrompts.push({ at: new Date().toISOString(), type: params.type, message: String(params.message ?? "").slice(0, 240) });
    page.cdp.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => undefined);
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (url.includes("/p6/") || url.includes("/api/")) apiCalls.push({ kind: "request", method: params.request.method, url: url.replace(baseUrl, ""), at: Date.now() });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/p6/") || url.includes("/api/")) apiCalls.push({ kind: "response", status: params.response.status, url: url.replace(baseUrl, "") });
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });

  const report = {
    contract: "cubi-publish-layouts-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    bundle: { fingerprint: bundleFingerprint, files: bundleFiles, served: servedBundles },
    project: ENTRY_PROJECT,
    runTag,
    helpKeys: { activity: "Alt-T, P, A", tracking: "Alt-T, P, T" },
    // Filled in writeReport from the letter the row actually advertised during the run.
    shippedKeys: null,
    seededTrackingLayouts: [],
    scenarios,
    screenshots,
    framesMissing,
    exceptions,
    consoleErrors,
    apiFailures,
    apiCalls,
    confirmPrompts,
    keyLog,
    downloads,
    downloadEvents,
  };

  function writeReport() {
    report.shippedKeys = {
      parentLetter: publishParentLetter,
      activity: publishParentLetter ? `Alt-T, ${publishParentLetter.toUpperCase()}, A` : null,
      tracking: publishParentLetter ? `Alt-T, ${publishParentLetter.toUpperCase()}, T` : null,
    };
    report.scenarios = scenarios;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    writeFileSync(join(outDir, "publish-layouts-v26.json"), JSON.stringify(report, null, 2));
  }

  try {
    await openProject(page);
    await installDigest(page);

    const baseline = await serverRegisters(page);
    assert(baseline.project.status === 200, `GET ${LAYOUTS_ROUTE}/project/activity answered ${baseline.project.status}`);
    assert(baseline.tracking.status === 200, `GET ${TRACKING_ROUTE} answered ${baseline.tracking.status}`);
    report.baseline = {
      activityLayoutName: baseline.project.layoutName,
      activityRevision: baseline.project.revision,
      activityVisibleColumns: baseline.project.visibleColumns.length,
      activityHiddenColumns: baseline.project.hiddenColumns,
      userScopeStatus: baseline.user.status,
      trackingLayouts: baseline.tracking.items.length,
    };
    assert(baseline.project.visibleColumns.length > 0, `the stored activity layout has no visible columns: ${JSON.stringify(baseline.project)}`);
    const grid = await gridView(page);
    assert(grid.total > 0, `the read model has no activities: ${JSON.stringify(grid)}`);

    const preexisting = new Set(baseline.tracking.items.map((item) => item.name));
    const wanted = [TABLE_LAYOUT_NAME, BAR_LAYOUT_NAME].filter((name) => !preexisting.has(name));
    report.seed = { created: wanted.length, reused: 2 - wanted.length };
    if (wanted.length) report.seededTrackingLayouts = await seedTrackingLayouts(page);
    const afterSeed = await serverRegisters(page);
    const tableLayout = afterSeed.tracking.items.find((item) => item.name === TABLE_LAYOUT_NAME);
    const barLayout = afterSeed.tracking.items.find((item) => item.name === BAR_LAYOUT_NAME);
    assert(tableLayout && barLayout, `the tracking layouts are not on the register: ${JSON.stringify(afterSeed.tracking.items)}`);

    await scenario("S1", "Tools models Publish as a flyout whose layout rows are commands, not announcements", async () => {
      await resetSurface(page);
      const steps = await sendChord(page, "Alt-T, <Publish letter>", [altLetter("t"), publishParentKey]);
      const state = await menuState(page);
      const parent = state.tools?.items.find((item) => item.id === "tools.publish");
      assert(parent, `Tools has no Publish row: ${JSON.stringify(state.tools?.items.map((item) => item.id))}`);
      assert(parent.submenu === "tools.publish", `the Publish row is not a submenu trigger: ${JSON.stringify(parent)}`);
      const flyout = state.flyouts.find((entry) => entry.key === "tools.publish");
      assert(flyout && !flyout.hidden, `the Publish flyout did not open: ${JSON.stringify(state.flyouts.map((entry) => entry.key))}`);
      const byId = Object.fromEntries(flyout.items.map((item) => [item.id, item]));
      assert(byId["tools.publish.activity-layouts"]?.access === "a" && byId["tools.publish.activity-layouts"]?.command === "dialog.publish-activity-layouts",
        `flyout Activity Layouts row: ${JSON.stringify(byId["tools.publish.activity-layouts"])}`);
      assert(byId["tools.publish.tracking-layouts"]?.access === "t" && byId["tools.publish.tracking-layouts"]?.command === "dialog.publish-tracking-layouts",
        `flyout Tracking Layouts row: ${JSON.stringify(byId["tools.publish.tracking-layouts"])}`);
      assert(byId["tools.publish.site"]?.command === "tools.publish.site",
        `Project Web Site row moved off the publisher command: ${JSON.stringify(byId["tools.publish.site"])}`);
      assert(!flyout.items.some((item) => item.disabled), `a Publish row is greyed: ${JSON.stringify(flyout.items.filter((item) => item.disabled))}`);
      return {
        // The letter is read off the live row, not hardcoded: Help p.16 gives Publish the parent letter P,
        // which ENG-KEY-K102 records is already spent on Reports, and the shell's own declaration of U is
        // dead because Update Progress is earlier in Tools and answers U at Alt-T, U (Help p.17). The
        // dedupe in assignItemAccessKeys leaves Publish the next free letter of its label.
        parentAccess: parent.access,
        helpParentAccess: "p (bound to tools.reports, ENG-KEY-K102)",
        declaredAccessKey: "b",
        updateProgressAccess: state.tools.items.find((item) => item.id === "tools.update-progress")?.access,
        steps: steps.map((step) => `${step.sent}->${step.flyouts.join(",")}`),
        rows: flyout.items.map((item) => `${item.id}:${item.access}->${item.command}`),
      };
    });

    await scenario("S2", "Help's literal Alt-T, P, A still reaches Reports, which is why the parent letter stays a divergence", async () => {
      await resetSurface(page);
      const steps = await sendChord(page, "Alt-T, P, A (Help's literal sequence)", [altLetter("t"), letterKey("p"), letterKey("a")]);
      const state = await menuState(page);
      // Measured, never presented as a pass: this is the reason K104/K105 cannot be VERIFIED on Help's own
      // keys even though both registers exist and publish.
      const opened = visibleFlyouts(state);
      const collision = {
        publishFlyout: opened.some((entry) => entry.key === "tools.publish"),
        reportsFlyout: opened.some((entry) => entry.key === "tools.reports"),
        reportsRows: opened.find((entry) => entry.key === "tools.reports")?.items.map((item) => `${item.id}:${item.access}`) ?? [],
        openDialogs: state.openDialogs,
      };
      await resetSurface(page);
      return { ...collision, steps: steps.map((step) => `${step.sent}->flyouts[${step.flyouts.join(",")}]-dialogs[${step.openDialogs.join(",")}]`) };
    });

    await scenario("S3", "K104: the shipped chord opens Select Activity Layouts to Publish with Help's single column", async () => {
      await resetSurface(page);
      const steps = await sendChord(page, "Alt-T, <Publish letter>, A", [altLetter("t"), publishParentKey, letterKey("a")]);
      const shown = await waitForRegister(page, ACTIVITY_DIALOG);
      const shape = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(ACTIVITY_DIALOG)});
        return {
          open: [...document.querySelectorAll("dialog[data-desktop-dialog]")].filter((item) => item.open).map((item) => item.getAttribute("data-desktop-dialog")),
          heading: (dialog.querySelector("h2")?.textContent || "").trim(),
          // The register's own headers, not any table on the page: a page-wide thead read would put the
          // activity grid's columns into the evidence.
          headers: [...dialog.querySelectorAll(".cp-register-table thead th")].map((th) => th.textContent.trim()),
          displayTypeText: /Display Type/i.test(dialog.textContent || ""),
          footer: [...dialog.querySelectorAll(".cp-dialog-buttons button")].map((button) => (button.textContent || "").trim() + (button.hasAttribute("disabled") ? "(disabled)" : "")),
          selectName: dialog.querySelector('button[value="select"]')?.getAttribute("name") ?? null,
        };
      })()`);
      assert(shape.open.length === 1 && shape.open[0] === "publish-activity-layouts",
        `Alt-T, ${publishParentLetter?.toUpperCase()}, A left these surfaces open: ${JSON.stringify({ open: shape.open, steps: steps.map((s) => s.openDialogs) })}`);
      assert(shape.heading === "Select Activity Layouts to Publish", `dialog heading is "${shape.heading}"`);
      assert(shape.headers[0] === "Activity View Name" && shape.headers.length === 2,
        `Help p.147 gives this register one column; headers are ${JSON.stringify(shape.headers)}`);
      assert(!shape.displayTypeText, "the activity register shows a Display Type column, which Help reserves for tracking layouts");
      assert(shape.footer.some((button) => button.startsWith("Select")) && shape.footer.some((button) => button.startsWith("Reload")) && shape.footer.some((button) => button.startsWith("Close")),
        `footer controls: ${JSON.stringify(shape.footer)}`);
      assert(shape.footer.some((button) => button.startsWith("Select(disabled)")), "Select is enabled before anything is picked");
      assert(shape.selectName === "publishActivityLayoutsAction", `Select posts as ${shape.selectName}`);
      return {
        steps: steps.map((step) => `${step.sent}->dialogs[${step.openDialogs.join(",")}]`),
        heading: shape.heading,
        headers: shape.headers,
        footer: shape.footer,
        rows: shown.names,
      };
    });

    await scenario("S3b", "The activity register offers exactly the stored layouts and nothing else", async () => {
      const shown = await waitForRegister(page, ACTIVITY_DIALOG);
      const stored = await serverRegisters(page);
      const expectedNames = [];
      if (stored.project.status === 200 && stored.project.layoutName) expectedNames.push(stored.project.layoutName);
      if (stored.user.status === 200) expectedNames.push(stored.user.layoutName || "User layout");
      assert(shown.rows.length === expectedNames.length,
        `register shows ${shown.rows.length} rows, the store holds ${expectedNames.length}: ${JSON.stringify({ dom: shown.names, stored: expectedNames, userScope: stored.user.status })}`);
      assert(expectedNames.every((name) => shown.names.includes(name)),
        `register names ${JSON.stringify(shown.names)}, stored layouts ${JSON.stringify(expectedNames)}`);
      assert(!shown.names.some((name) => !expectedNames.includes(name)),
        `register invented a layout the store does not have: ${JSON.stringify(shown.names)}`);
      return {
        domNames: shown.names,
        storedNames: expectedNames,
        userScopeStatus: stored.user.status,
        storedVisibleColumns: stored.project.visibleColumns.map((column) => `${column.id}->${column.label ?? column.id}`),
        storedHiddenColumns: stored.project.hiddenColumns,
      };
    });

    await scenario("S4", "K104 Select writes a snapshot whose columns are the layout's and whose rows are the whole read model", async () => {
      const before = await serverRegisters(page);
      const view = await gridView(page);
      const writesBefore = apiCalls.length;
      const shown = await waitForRegister(page, ACTIVITY_DIALOG);
      const rowId = shown.rows[0];
      assert(rowId, `no register row to publish: ${JSON.stringify(shown)}`);
      const gate = await pickLayout(page, ACTIVITY_DIALOG, rowId, true);
      assert(gate.checked.includes(rowId), `the pick never reached the form: ${JSON.stringify(gate)}`);
      const file = await selectAndCollect(page, ACTIVITY_DIALOG, "S4");
      downloads.push({ kind: "activity", layoutId: rowId, fileName: file.fileName, bytes: file.bytes, claimedRows: file.claimedRows, claimedColumns: file.claimedColumns, clickAt: file.clickAt, wroteAt: file.wroteAt, archivedTo: file.archivedTo, removedFromDownloadFolder: file.removedFromDownloadFolder, chromeEvents: file.chromeEvents.join(" | ") });
      const settled = await waitForRegister(page, ACTIVITY_DIALOG, [rowId]);
      const headings = snapshotHeadings(file.text);
      const body = snapshotBodyRows(file.text);
      const expected = expectedHeadings(before.project.visibleColumns);
      const idColumn = expected.findIndex((heading, index) => ["activity.id", "activity_id"].includes(before.project.visibleColumns[index].id));
      const checks = {
        titledByLayout: new RegExp(`<title>${escapeRegex(before.project.layoutName)} — Activity Layout</title>`).test(file.text),
        ltrDir: /dir="ltr"/.test(file.text),
        snapshotNote: /not interactive/i.test(file.text),
        noDisplayType: !/Display Type/.test(file.text),
        footerNamesLayout: file.text.includes(`Layout: ${before.project.layoutName}`),
        hiddenColumnAbsent: before.project.hiddenColumns.every((fieldId) => !headings.includes(fieldId) && !headings.includes("Never published")),
        rowWidth: body.every((cells) => cells.length === headings.length),
        noteNamesFile: settled.writtenNote.includes(file.fileName),
      };
      assert(checks.titledByLayout, `snapshot title wrong: ${file.text.slice(0, 300)}`);
      assert(checks.snapshotNote, "the snapshot does not say it is a non-interactive snapshot (Help p.146 content contract)");
      assert(checks.noDisplayType, "an activity snapshot carries Help's tracking-only Display Type line");
      assert(checks.footerNamesLayout, "the snapshot does not name the layout it came from");
      assert(headings.length === expected.length && headings.every((heading, index) => heading === expected[index]),
        `snapshot headings ${JSON.stringify(headings)} are not the stored layout's visible columns in its own order ${JSON.stringify(expected)}`);
      assert(checks.hiddenColumnAbsent, `a column the layout hides reached the file: ${JSON.stringify({ headings, hidden: before.project.hiddenColumns })}`);
      assert(body.length === view.total, `snapshot wrote ${body.length} rows, the read model holds ${view.total} and the grid painted ${view.paintedRows}`);
      assert(body.length === file.claimedRows && headings.length === file.claimedColumns,
        `the dialog's note claims ${file.claimedRows} × ${file.claimedColumns} for ${file.fileName}, the bytes hold ${body.length} × ${headings.length}`);
      assert(checks.rowWidth, "a snapshot row does not line up with its headings");
      const values = body.flat().filter((cell) => cell !== "");
      assert(values.length > 0, "the snapshot has no values at all, so the cells were not read from the model");
      if (idColumn >= 0 && view.ids.length) {
        const published = body.map((cells) => cells[idColumn]);
        assert(view.ids.every((id) => published.includes(id)),
          `snapshot lost grid activities: ${JSON.stringify({ gridIds: view.ids.slice(0, 4), published: published.slice(0, 4) })}`);
      }
      const gridNames = view.names.filter(Boolean);
      if (gridNames.length) {
        const publishedText = body.map((cells) => cells.join("|")).join("\n");
        assert(gridNames.slice(0, 5).every((name) => publishedText.includes(name)),
          `snapshot cells do not carry the grid's own activity names: ${JSON.stringify({ grid: gridNames.slice(0, 3), published: publishedText.split("\n").slice(0, 3) })}`);
      }
      assert(checks.noteNamesFile && /Snapshot written this session/.test(settled.writtenNote),
        `the dialog's own note does not report the file: "${settled.writtenNote}"`);
      const after = await serverRegisters(page);
      const writes = writeCallsSince(writesBefore);
      assert(after.project.revision === before.project.revision && after.project.columnsDigest === before.project.columnsDigest,
        `publishing rewrote the stored activity layout: ${JSON.stringify({ before: before.project.revision, after: after.project.revision })}`);
      assert(!writes.length, `publishing issued register writes: ${JSON.stringify(writes)}`);
      return {
        fileName: file.fileName,
        bytes: file.bytes,
        headings,
        bodyRows: body.length,
        readModelTotal: view.total,
        paintedRows: view.paintedRows,
        firstRows: body.slice(0, 2),
        dialogNote: settled.writtenNote.slice(0, 220),
        layoutRevisionBefore: before.project.revision,
        layoutRevisionAfter: after.project.revision,
        registerWrites: writes,
        checks,
      };
    });

    await scenario("S4b", "The snapshot ignores the view: a narrowed grid still publishes every project element", async () => {
      // Help p.146: "Regardless of the view settings, layouts are published with all project elements
      // expanded." So narrow the grid first, then publish and count the rows the file carries.
      const wide = await gridView(page);
      const term = discriminatingToken(wide.names);
      assert(term.length >= 4, `no quick-search term could be derived from the painted names: ${JSON.stringify(wide.names)}`);
      const applied = await page.evaluate(`(() => {
        const box = document.querySelector("[data-activity-filter]");
        if (!box) return { applied: false, reason: "no quick-search control" };
        box.value = ${JSON.stringify(term)};
        box.dispatchEvent(new Event("input", { bubbles: true }));
        return { applied: true, value: box.value };
      })()`);
      assert(applied.applied, `the view has no quick-search control to narrow it: ${JSON.stringify(applied)}`);
      let narrowed = wide;
      for (let round = 0; round < 40 && !(narrowed.searchMatched < wide.total); round += 1) {
        await sleep(250);
        narrowed = await gridView(page);
      }
      assert(narrowed.searchMatched < wide.total, `the quick search "${term}" narrowed nothing: ${JSON.stringify({ wide, narrowed })}`);
      assert(narrowed.total === wide.total, `narrowing the view changed the read model's total: ${JSON.stringify({ wide, narrowed })}`);
      assert(narrowed.paintedRows < wide.paintedRows,
        `the search scope shrank but the painted grid did not: ${JSON.stringify({ paintedWide: wide.paintedRows, paintedNarrow: narrowed.paintedRows, narrowed })}`);
      // Re-open through the keys: the claim is about the published file, and a register that survived a
      // re-render would make the "regardless of the view settings" evidence ambiguous.
      await resetSurface(page);
      await sendChord(page, "Alt-T, <Publish letter>, A (while the grid is narrowed)", [altLetter("t"), publishParentKey, letterKey("a")]);
      const shown = await waitForRegister(page, ACTIVITY_DIALOG);
      const pick = await pickLayout(page, ACTIVITY_DIALOG, shown.rows[0], true);
      assert(pick.checked.includes(shown.rows[0]), `the pick never reached the form while narrowed: ${JSON.stringify(pick)}`);
      const file = await selectAndCollect(page, ACTIVITY_DIALOG, "S4b");
      const body = snapshotBodyRows(file.text);
      downloads.push({ kind: "activity-while-narrowed", fileName: file.fileName, bytes: file.bytes, bodyRows: body.length, gridSearchMatched: narrowed.searchMatched, gridSearchTerm: term, claimedRows: file.claimedRows, claimedColumns: file.claimedColumns, writesAnnounced: file.writeCount, noteBefore: file.noteBefore.slice(0, 200), noteAfter: file.noteAfter.slice(0, 260), clickAt: file.clickAt, wroteAt: file.wroteAt, archivedTo: file.archivedTo, removedFromDownloadFolder: file.removedFromDownloadFolder, chromeEvents: file.chromeEvents.join(" | ") });
      assert(body.length === wide.total,
        `snapshot wrote ${body.length} rows while the grid showed ${narrowed.searchMatched} of ${wide.total}: Help publishes all elements regardless of the view`);
      // The second publish of one layout overwrites the same path, so the write is proved by its ordering:
      // the file the run archived has to post-date the click that produced it.
      assert(Date.parse(file.wroteAt) >= Date.parse(file.clickAt),
        `the narrowed publish's file was last written ${file.wroteAt}, before the click at ${file.clickAt}`);
      assert(file.bytes === statSync(join(downloadArchiveDir, `S4b-${file.fileName}`)).size,
        `the archived snapshot does not hold the bytes that were read: ${JSON.stringify({ archivedTo: file.archivedTo, bytes: file.bytes })}`);
      assert(body.length === file.claimedRows,
        `the note claims ${file.claimedRows} rows for ${file.fileName} while the bytes hold ${body.length}`);
      await page.evaluate(`(() => {
        const box = document.querySelector("[data-activity-filter]");
        if (!box) return false;
        box.value = "";
        box.dispatchEvent(new Event("input", { bubbles: true }));
        return true;
      })()`);
      await sleep(700);
      const restored = await gridView(page);
      assert(restored.searchMatched === wide.total, `clearing the quick search did not restore the view: ${JSON.stringify({ wide, restored })}`);
      return {
        searchTerm: term,
        gridWide: { total: wide.total, search: wide.searchMatched, painted: wide.paintedRows },
        gridNarrow: { total: narrowed.total, search: narrowed.searchMatched, visible: narrowed.visible, painted: narrowed.paintedRows },
        snapshotRows: body.length,
        snapshotBytes: file.bytes,
        gridRestored: { total: restored.total, search: restored.searchMatched },
      };
    });

    await scenario("S5", "K105: the shipped chord opens Select Tracking Layouts to Publish over the stored layouts", async () => {
      await resetSurface(page);
      const stored = await serverRegisters(page);
      const steps = await sendChord(page, "Alt-T, <Publish letter>, T", [altLetter("t"), publishParentKey, letterKey("t")]);
      const shown = await waitForRegister(page, TRACKING_DIALOG, [tableLayout.layout_id, barLayout.layout_id]);
      const shape = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(TRACKING_DIALOG)});
        return {
          open: [...document.querySelectorAll("dialog[data-desktop-dialog]")].filter((item) => item.open).map((item) => item.getAttribute("data-desktop-dialog")),
          heading: (dialog.querySelector("h2")?.textContent || "").trim(),
          headers: [...dialog.querySelectorAll(".cp-register-table thead th")].map((th) => th.textContent.trim()),
          sortIsColumnLabelButton: Boolean(dialog.querySelector("[data-publish-sort-display-type]")) && dialog.querySelector("[data-publish-sort-display-type]")?.closest("th")?.textContent.includes("Display Type"),
          selectName: dialog.querySelector('button[value="select"]')?.getAttribute("name") ?? null,
          footer: [...dialog.querySelectorAll(".cp-dialog-buttons button")].map((button) => (button.textContent || "").trim()),
        };
      })()`);
      assert(shape.open.length === 1 && shape.open[0] === "publish-tracking-layouts",
        `Alt-T, ${publishParentLetter?.toUpperCase()}, T left these surfaces open: ${JSON.stringify({ open: shape.open, steps: steps.map((step) => step.openDialogs) })}`);
      assert(shape.heading === "Select Tracking Layouts to Publish", `dialog heading is "${shape.heading}"`);
      assert(shape.headers[0] === "Tracking Layout" && shape.headers[1] === "Display Type",
        `Help p.161 gives this register Tracking Layout + Display Type; headers are ${JSON.stringify(shape.headers)}`);
      assert(shape.sortIsColumnLabelButton, "the Display Type column label is not clickable");
      assert(shape.selectName === "publishTrackingLayoutsAction", `Select posts as ${shape.selectName}`);
      const seededRows = shown.rows
        .map((id, index) => ({ id, name: shown.names[index], displayType: shown.displayTypes[index] }))
        .filter((row) => [tableLayout.layout_id, barLayout.layout_id].includes(row.id));
      const byName = Object.fromEntries(seededRows.map((row) => [row.name, row.displayType]));
      assert(byName[TABLE_LAYOUT_NAME] === "Project Table" && byName[BAR_LAYOUT_NAME] === "Project Bar Chart",
        `Display Type cells do not come from the stored kind: ${JSON.stringify({ byName, stored: [tableLayout.kind, barLayout.kind] })}`);
      assert(shown.rows.length === stored.tracking.items.length,
        `register shows ${shown.rows.length} rows, the server list has ${stored.tracking.items.length}`);
      assert(stored.tracking.items.every((item) => shown.rows.includes(item.layout_id)),
        `register does not carry the whole stored list: ${JSON.stringify({ dom: shown.rows, server: stored.tracking.items.map((i) => i.layout_id) })}`);
      return {
        steps: steps.map((step) => `${step.sent}->dialogs[${step.openDialogs.join(",")}]`),
        heading: shape.heading,
        headers: shape.headers,
        footer: shape.footer,
        sortDirectionAtOpen: shown.sortDirection,
        domRows: shown.rows.length,
        serverRows: stored.tracking.items.length,
        seededRows,
      };
    });

    await scenario("S6", "K105 Select publishes each visible pane, headed by the layout's own labels", async () => {
      const document = await serverTrackingDocument(page, tableLayout.layout_id);
      assert(document.status === 200, `GET ${TRACKING_ROUTE}/${tableLayout.layout_id} answered ${document.status}`);
      const visiblePane = document.panes.find((pane) => pane?.visible && pane.columns.length);
      const hiddenPane = document.panes.find((pane) => pane && !pane.visible);
      assert(visiblePane && hiddenPane, `the seeded document lost its panes: ${JSON.stringify(document.panes)}`);
      const writesBefore = apiCalls.length;
      const shown = await waitForRegister(page, TRACKING_DIALOG, [tableLayout.layout_id]);
      assert(shown.displayTypes[shown.rows.indexOf(tableLayout.layout_id)] === "Project Table",
        `the register row lost its Display Type before Select: ${JSON.stringify(shown.displayTypes)}`);
      await pickLayout(page, TRACKING_DIALOG, tableLayout.layout_id, true);
      const file = await selectAndCollect(page, TRACKING_DIALOG, "S6");
      downloads.push({ kind: "tracking", layoutId: tableLayout.layout_id, fileName: file.fileName, bytes: file.bytes, claimedRows: file.claimedRows, claimedColumns: file.claimedColumns, clickAt: file.clickAt, wroteAt: file.wroteAt, archivedTo: file.archivedTo, removedFromDownloadFolder: file.removedFromDownloadFolder, chromeEvents: file.chromeEvents.join(" | ") });
      const settled = await waitForRegister(page, TRACKING_DIALOG, [tableLayout.layout_id]);
      const headings = snapshotHeadings(file.text);
      const body = snapshotBodyRows(file.text);
      const expected = expectedHeadings(visiblePane.columns);
      const sections = snapshotSections(file.text);
      const restored = await gridView(page);
      assert(/Display Type: Project Table/.test(file.text), "the tracking snapshot does not carry its Display Type");
      assert(new RegExp(`<title>${escapeRegex(TABLE_LAYOUT_NAME)} — Tracking Layout</title>`).test(file.text), `snapshot title wrong: ${file.text.slice(0, 300)}`);
      assert(sections.length === 1 && sections[0] === "Table",
        `only the visible pane may be written, in Help's own words: ${JSON.stringify({ sections, storedTop: visiblePane.pane, storedBottom: hiddenPane.pane })}`);
      assert(headings.length === expected.length && headings.every((heading, index) => heading === expected[index]),
        `snapshot headings ${JSON.stringify(headings)} are not the pane's visible columns ${JSON.stringify(expected)}`);
      assert(headings.includes("activity.unlabelled_probe"), "a column with no stored label was not headed by its field id");
      assert(!headings.includes("Never published") && !headings.includes("activity.hidden_probe"), "a hidden column reached the snapshot");
      assert(body.length === restored.total, `snapshot wrote ${body.length} rows, the read model holds ${restored.total}`);
      assert(body.length === file.claimedRows && headings.length === file.claimedColumns,
        `the dialog's note claims ${file.claimedRows} × ${file.claimedColumns} for ${file.fileName}, the bytes hold ${body.length} × ${headings.length}`);
      assert(body.every((cells) => cells.length === headings.length), "a snapshot row does not line up with its headings");
      assert(body.some((cells) => cells.some((cell) => cell !== "")), "the snapshot has no values at all");
      assert(settled.writtenNote.includes(file.fileName), `the dialog's note does not report the file: "${settled.writtenNote}"`);
      const afterDocument = await serverTrackingDocument(page, tableLayout.layout_id);
      const writes = writeCallsSince(writesBefore);
      assert(afterDocument.revision === document.revision && afterDocument.digest === document.digest,
        `publishing rewrote the stored tracking layout: ${JSON.stringify({ before: document.revision, after: afterDocument.revision })}`);
      assert(!writes.length, `publishing issued register writes: ${JSON.stringify(writes)}`);
      return {
        fileName: file.fileName,
        bytes: file.bytes,
        sections,
        headings,
        bodyRows: body.length,
        readModelTotal: restored.total,
        hiddenPane: hiddenPane.pane,
        firstRows: body.slice(0, 2),
        documentRevisionBefore: document.revision,
        documentRevisionAfter: afterDocument.revision,
        registerWrites: writes,
        dialogNote: settled.writtenNote.slice(0, 220),
      };
    });

    await scenario("S7", "Clicking the Display Type label reorders the display and leaves the stored register alone", async () => {
      const stored = await serverRegisters(page);
      const writesBefore = apiCalls.length;
      const atOpen = await waitForRegister(page, TRACKING_DIALOG, [tableLayout.layout_id, barLayout.layout_id]);
      const seededIds = [tableLayout.layout_id, barLayout.layout_id];
      const clicks = [];
      for (const expectedDirection of ["asc", "desc", "none"]) {
        const clicked = await page.evaluate(`(() => {
          const button = document.querySelector(${JSON.stringify(TRACKING_DIALOG)} + " [data-publish-sort-display-type]");
          if (!button) return false;
          button.click();
          return true;
        })()`);
        assert(clicked, "the Display Type column label is missing");
        let after = null;
        for (let round = 0; round < 50; round += 1) {
          after = await readRegister(page, TRACKING_DIALOG);
          if (after.sortDirection === expectedDirection && !after.busy && !after.loading) break;
          await sleep(200);
        }
        assert(after.sortDirection === expectedDirection,
          `the label click left sort at ${after.sortDirection}, expected ${expectedDirection}: ${JSON.stringify(after)}`);
        assert(after.rows.length === atOpen.rows.length, `sorting dropped register rows: ${JSON.stringify({ before: atOpen.rows, after: after.rows })}`);
        clicks.push({
          direction: after.sortDirection,
          order: after.rows,
          displayTypes: after.rows.map((id) => after.displayTypes[after.rows.indexOf(id)] ?? null),
          seededOrder: after.rows.filter((id) => seededIds.includes(id)),
          // The arrow is a descriptive field, and it only reads as one when the call is invoked: an un-invoked
          // arrow comes back from Runtime.evaluate as a function object, which stringifies as [object Object].
          arrow: await page.evaluate(`(() => document.querySelector(${JSON.stringify(TRACKING_DIALOG)} + " [data-publish-sort-direction]")?.textContent.trim() ?? null)()`),
        });
      }
      const asc = clicks[0];
      const desc = clicks[1];
      assert(asc.seededOrder.length === 2 && desc.seededOrder.length === 2, `the seeded rows vanished: ${JSON.stringify(clicks.map((c) => c.seededOrder))}`);
      assert(asc.seededOrder.join(">") !== desc.seededOrder.join(">"),
        `asc and desc give the same order, so the sort is inert: ${JSON.stringify({ asc: asc.seededOrder, desc: desc.seededOrder })}`);
      // Help's own claim about the label is "To sort the display, click the Display Type column label", so
      // the check is that the column reads ordered after the click - over every row, not just the seeded two.
      const ordered = (values, direction) => values.every((value, index) => index === 0 || (direction === "asc" ? value >= values[index - 1] : value <= values[index - 1]));
      assert(ordered(asc.displayTypes, "asc"), `the ascending click left the Display Type column unordered: ${JSON.stringify(asc.displayTypes)}`);
      assert(ordered(desc.displayTypes, "desc"), `the descending click left the Display Type column unordered: ${JSON.stringify(desc.displayTypes)}`);
      assert(clicks[2].seededOrder.join(">") === atOpen.rows.filter((id) => seededIds.includes(id)).join(">"),
        `the third click did not return the register to the server's order: ${JSON.stringify({ atOpen: atOpen.rows, third: clicks[2].order })}`);
      const afterStore = await serverRegisters(page);
      const writes = writeCallsSince(writesBefore);
      assert(JSON.stringify(afterStore.tracking.items) === JSON.stringify(stored.tracking.items),
        `the server list moved while the display was being sorted: ${JSON.stringify({ before: stored.tracking.items, after: afterStore.tracking.items })}`);
      assert(!writes.length, `sorting issued register writes: ${JSON.stringify(writes)}`);
      return {
        orderAtOpen: atOpen.rows,
        displayTypeAtOpen: atOpen.displayTypes,
        clicks,
        serverOrderBefore: stored.tracking.items.map((item) => `${item.name}:${item.kind}`),
        serverOrderAfter: afterStore.tracking.items.map((item) => `${item.name}:${item.kind}`),
        registerWrites: writes,
      };
    });

    await scenario("S8", "Close leaves nothing open and stores nothing; a mid-read dismissal is recorded, not asserted", async () => {
      await resetSurface(page);
      const storedBefore = await serverRegisters(page);
      const writesBefore = apiCalls.length;
      await sendChord(page, "Alt-T, <Publish letter>, A", [altLetter("t"), publishParentKey, letterKey("a")]);
      const opened = await waitForRegister(page, ACTIVITY_DIALOG);
      const cancelled = await page.evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(ACTIVITY_DIALOG)} + " [data-dialog-cancel]");
        if (!button) return false;
        button.click();
        return true;
      })()`);
      assert(cancelled, "the register renders no Close button");
      await sleep(500);
      const closed = await menuState(page);
      const writes = writeCallsSince(writesBefore);
      assert(closed.openDialogs.length === 0, `a dialog is still open after Close: ${JSON.stringify(closed.openDialogs)}`);
      assert(!visibleFlyouts(closed).length, `a flyout is still open after Close: ${JSON.stringify(visibleFlyouts(closed).map((entry) => entry.key))}`);
      assert(!writes.length, `opening and closing the register wrote to a register: ${JSON.stringify(writes)}`);
      const storedAfter = await serverRegisters(page);
      assert(storedAfter.project.revision === storedBefore.project.revision, "the stored activity layout changed while the register was open");
      assert(JSON.stringify(storedAfter.tracking.items) === JSON.stringify(storedBefore.tracking.items), "the tracking list changed while the register was open");

      // Recorded, not asserted: escaping this dialog while its own register read is in flight is undone by the
      // tail of that read (publishLayoutsReopen -> openDesktopDialog), the same reference defect CB-26 measured
      // for Report Groups. No register row claims Escape behaviour, so it belongs to that reference row rather
      // than to K104.
      await resetSurface(page);
      await sendChord(page, "Alt-T, <Publish letter>, A (second open, Escape during the read)", [altLetter("t"), publishParentKey, letterKey("a")]);
      const atEscape = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(ACTIVITY_DIALOG)});
        return {
          open: [...document.querySelectorAll("dialog[data-desktop-dialog]")].filter((item) => item.open).map((item) => item.getAttribute("data-desktop-dialog")),
          loading: Boolean(dialog?.querySelector("[data-publish-layouts-loading]")),
          busy: Boolean(dialog?.querySelector("[data-publish-layouts-busy]")),
          rows: dialog ? dialog.querySelectorAll("[data-publish-layout-row]").length : null,
        };
      })()`);
      await pressKey(page, ESCAPE);
      const immediatelyAfter = await menuState(page);
      await sleep(1800);
      const afterLateResolve = await menuState(page);
      await resetSurface(page);
      return {
        rowsWhileOpen: opened.rows.length,
        afterClose: { dialogs: closed.openDialogs, flyouts: visibleFlyouts(closed).map((entry) => entry.key) },
        writesDuringSession: writes,
        escapeDuringLoad: {
          atEscape,
          closedAtEscape: immediatelyAfter.openDialogs.length === 0,
          openAgainAfterRead: afterLateResolve.openDialogs.includes("publish-activity-layouts"),
        },
      };
    });

    await resetSurface(page);
    report.tail = {
      registers: await serverRegisters(page),
      grid: await gridView(page),
      downloadsOnDisk: readdirSync(downloadDir).map((name) => ({ name, bytes: Buffer.byteLength(readFileSync(join(downloadDir, name)), "utf8") })),
    };
    assert(!apiFailures.length, `server errors during the witness: ${JSON.stringify(apiFailures.slice(0, 4))}`);
    assert(!exceptions.length, `page exceptions during the witness: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(downloads.length === 3, `expected three published files, the run produced: ${JSON.stringify(downloads)}`);
    await capture("final");
    writeReport();
    log(`\n${report.passed} pass / ${report.failed} fail — ${join(outDir, "publish-layouts-v26.json")}`);
  } catch (error) {
    const fatal = String(error && error.stack ? error.stack : error);
    report.fatal = fatal;
    // A fatal that escapes outside a recorded leg has to reach the list the stamp scores, or the artifact of a run
    // that never finished reads `status: passed` - the shape HS-007 booked for `edit-replace-v26`. Only when no
    // recorded leg already failed, so an ordinary red run keeps its own scenario count.
    if (!scenarios.some((entry) => entry.status === "fail")) {
      record("fatal", "the walk threw outside its recorded legs", "fail", { error: fatal });
    }
    log(`\nFAIL ${fatal}`);
    process.exitCode = 1;
  } finally {
    // Released before anything is serialised, and after the last call that needs the preview: a write that threw
    // between these two lines would leave the runner holding the port it booted, which is the ordering
    // apps/web/e2e/witness-boot.test.mjs refuses a seventh of.
    if (witness?.stop) await witness.stop();
    stampWitnessReport(report, scenarios);
    writeReport();
    await chrome.stop().catch(() => undefined);
  }
}

await main().catch(async (error) => {
  // main() records its own failures; this clause is only for the paths that never reach its teardown, so a boot
  // that throws on an unhealthy health check cannot leave the runner holding the port it booted.
  log(`\nBOOT OR TEARDOWN FAILED ${String(error && error.stack ? error.stack : error)}`);
  if (witness?.stop) await witness.stop().catch(() => {});
  process.exitCode = 1;
});
