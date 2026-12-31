#!/usr/bin/env node
/**
 * Engineering V26 audit, Stage 2 + Stage 3 runtime instrument.
 *
 * Evidence label: LOCAL_RUNTIME (fresh managed preview runtime, temporary
 * SQLite, own port). Never presented as OFFICIAL_PREVIEW evidence.
 *
 * One Chrome for the whole run (launchChrome() exposes .stop(), not .kill();
 * leaking a second headless instance on this 8 GiB box is what killed the
 * DevTools socket in the earlier attempts).
 *
 * PHASES=search,keys,en  (default: all)
 */
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { spawn } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";

/**
 * Harness fix (audit task: separate harness failures from product defects):
 * the instrument used to import the runner through "./repo/...", which only
 * resolved when the file was copied next to a checkout and run from that
 * directory. The repository root is now derived from the module location, so
 * the versioned copy in docs/qa/tools produces the same measurements as a
 * scratch copy anywhere else.
 */
function findRepoRoot(start) {
  for (let dir = start, depth = 0; depth < 10; depth += 1) {
    if (existsSync(join(dir, "apps", "web", "e2e", "preview-e2e.mjs"))) return dir;
    const parent = dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  throw new Error(`REPO_ROOT_MISSING from ${start}`);
}

const REPO_ROOT = findRepoRoot(dirname(fileURLToPath(import.meta.url)));
const { Page, launchChrome, startManagedRuntime, gitHead, artifactsDir } = await import(
  pathToFileURL(join(REPO_ROOT, "apps", "web", "e2e", "preview-e2e.mjs")).href
);

const PHASES = (process.env.PHASES || "search,keys,en").split(",").map((s) => s.trim()).filter(Boolean);
// Rows to re-measure even when the stage file says the sweep is already done.
// Without this the resume cache copies the old (blind) measurement forward.
const REDO = new Set((process.env.REDO_ROWS || "").split(",").map((v) => v.trim().toUpperCase()).filter(Boolean));
/* Harness fix (a forced re-probe that never forced anything): rows are addressed as
   ENG-KEY-K032 but REDO_ROWS is written as K032, so REDO.has(row_id) was always false and
   sweepPlans reused the carried measurement. Stage37 and stage38 both "re-ran K032" while
   actually copying the stage35 record forward, which is why the new multi-selection logic
   never showed up in their output. Accept either the full id or its trailing key. */
const redoWants = (rowId) => {
  const id = String(rowId ?? "").toUpperCase();
  return REDO.has("ALL") || REDO.has(id) || REDO.has(id.split("-").pop());
};
/**
 * Commands whose documented precondition is a range of activities rather than one row. Help
 * describes Unlink Activities as removing the relationships "between the selected activities",
 * and the shell greys the row until caps.hasMultiSelection
 * (apps/web/src/workspace-desktop-shell.ts:1158 -> main.ts:3120), so measuring it against a
 * single selection can only ever show a disabled row. The grid widens a selection through
 * shift-click (apps/web/src/workspace-view.ts:1764-1766), which is what the probe uses.
 */
const MULTI_SELECT_COMMANDS = new Set((process.env.MULTI_COMMANDS || "edit.unlink").split(",").map((v) => v.trim()).filter(Boolean));
const PROJECT = "preview-rps-01";
const OUT = join(artifactsDir, process.env.STAGE_DIR || "stage23b");
mkdirSync(OUT, { recursive: true });

const CTRL = 2;
const ALT = 1;
const SHIFT = 8;

const log = (m) => process.stdout.write(`${m}${String.fromCharCode(10)}`);
const NL = String.fromCharCode(10);
const store = (name, value) => writeFileSync(join(OUT, name), `${JSON.stringify(value, null, 2)}\n`);

const DIALOG_SEL = '[data-desktop-dialog="shortcuts"][open]';
const SEARCH_SEL = `${DIALOG_SEL} [data-shortcut-search]`;

/* ---------------------------------------------------------------- key model */

const FUN = {
  F1: 112, F2: 113, F3: 114, F4: 115, F5: 116, F6: 117, F7: 118, F8: 119, F9: 120, F10: 121, F11: 122, F12: 123,
  Insert: 45, Delete: 46, Escape: 27, Enter: 13, Home: 36, End: 35, PageUp: 33, PageDown: 34,
  ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40,
};
const LETTER = { a: 65, b: 66, c: 67, d: 68, e: 69, f: 70, g: 71, h: 72, i: 73, j: 74, k: 75, l: 76, m: 77, n: 78, o: 79, p: 80, q: 81, r: 82, s: 83, t: 84, u: 85, v: 86, w: 87, x: 88, y: 89, z: 90 };

function normalizeCombo(sequence) {
  // "Shift+<F9>" | "Ctrl+Alt+<F1>" | "<F5>" | "Ctrl+N"  ->  { key, code, keyCode, modifiers, label }
  let rest = sequence.replace(/\s+/g, "");
  let modifiers = 0;
  const parts = [];
  for (const [name, bit] of [["Ctrl", CTRL], ["Alt", ALT], ["Shift", SHIFT]]) {
    if (rest.toLowerCase().startsWith(name.toLowerCase() + "+")) {
      modifiers |= bit;
      parts.push(name);
      rest = rest.slice(name.length + 1);
    }
  }
  rest = rest.replace(/[<>]/g, "");
  if (/^ins$/i.test(rest)) rest = "Insert";
  if (/^del$/i.test(rest)) rest = "Delete";
  if (/^F\d{1,2}$/.test(rest)) parts.push(rest);
  else if (rest.length > 1) parts.push(rest);
  else parts.push(rest.toLowerCase());
  const keyName = rest.length > 1 ? rest.toLowerCase() : rest.toLowerCase();
  const code = FUN[rest] ? (["Insert", "Delete"].includes(rest) ? rest : rest) : `Key${rest.toUpperCase()}`;
  const keyCode = FUN[rest] ?? LETTER[keyName] ?? 0;
  const displayKey = FUN[rest] ? rest : keyName;
  return { key: displayKey, code, windowsVirtualKeyCode: keyCode, modifiers, label: parts.join("+") };
}

/* --------------------------------------------------------- Help register read */

// The register is a versioned artefact of the audit; reading it from the
// repository instead of the current directory keeps a re-run reproducible.
const REGISTER_FILE = [
  join(process.cwd(), "help-key-register.tsv"),
  join(REPO_ROOT, "docs", "workspace", "evidence", "v26-keyboard-parity-2026-12-01", "help-key-register.tsv"),
].find((file) => existsSync(file));

function helpRows() {
  if (!REGISTER_FILE) throw new Error("HELP_REGISTER_MISSING: no help-key-register.tsv in cwd or in the evidence folder");
  const [header, ...lines] = readFileSync(REGISTER_FILE, "utf8").split(/\r?\n/).filter(Boolean);
  void header;
  return lines.map((line) => {
    const [row_id, pdf_page, printed_page, help_topic, kind, menu, sequence, command, note] = line.split("\t");
    return { row_id, pdf_page: Number(pdf_page), printed_page: Number(printed_page), help_topic, kind, menu, sequence, command, note };
  });
}

const HELP = helpRows();
const BROWSER_RESERVED = new Set(["Ctrl+W", "Ctrl+P", "Ctrl+R", "Ctrl+N", "Ctrl+F", "Ctrl+Alt+F1"]);
const DIRECT = HELP
  .filter((r) => r.kind === "shortcut key" || !/alt/i.test(r.sequence))
  .sort((a, b) => Number(BROWSER_RESERVED.has(a.sequence.replace(/\s+/g, ""))) - Number(BROWSER_RESERVED.has(b.sequence.replace(/\s+/g, ""))));
const HOT = HELP.filter((r) => r.kind === "hot key");

const MENU_LETTERS = [...new Set(HOT.map((r) => (r.sequence.match(/Alt-([A-Za-z])/) ?? [, ""])[1].toLowerCase()))].filter(Boolean);
log(`Help register: ${HELP.length} rows, ${DIRECT.length} direct combos, ${HOT.length} hot keys, Alt menu letters: ${MENU_LETTERS.join(",")}`);

/* ------------------------------------------------------------------- runtime */

let runtime = null;
let chrome = null;
let page = null;
let apiWrites = [];
let nativeDialogs = [];
let baseUrl = "";

/**
 * Harness fix: the page loads dist/web/src/main.bundle.js, not the TypeScript
 * sources. An instrument that only boots the server keeps measuring whatever the
 * last build produced, so a product fix can be scored as still missing. The bundle
 * is rebuilt (and its Batch-A marker verified) before any key is pressed.
 */
async function buildWeb() {
  if (process.env.SKIP_BUILD === "1") {
    log("  SKIP_BUILD=1 -> measuring the existing bundle (not a fresh-product run)");
    return { skipped: true };
  }
  log("  building apps/web (tsc + esbuild) ...");
  const t0 = Date.now();
  await new Promise((resolve, reject) => {
    const child = spawn("npm", ["run", "build"], {
      cwd: join(REPO_ROOT, "apps", "web"),
      stdio: ["ignore", "pipe", "pipe"],
      shell: process.platform === "win32",
    });
    let out = "";
    child.stdout.on("data", (d) => { out += d; });
    child.stderr.on("data", (d) => { out += d; });
    child.on("error", reject);
    child.on("exit", (code) => (code === 0 ? resolve(out) : reject(new Error(`BUILD_FAILED ${code}: ${out.split("\n").slice(-6).join(" | ")}`))));
  });
  const bundle = join(REPO_ROOT, "apps", "web", "dist", "web", "src", "main.bundle.js");
  const stat = existsSync(bundle) ? statSync(bundle) : null;
  const text = stat ? readFileSync(bundle, "utf8") : "";
  const markers = ["edit.assign", "tools.monitor-thresholds", "project.thresholds"].filter((m) => text.includes(m));
  store("build.json", {
    at: new Date().toISOString(), seconds: Math.round((Date.now() - t0) / 1000),
    bundle: stat?.mtime?.toISOString() ?? null, bytes: stat?.size ?? 0, markers,
  });
  log(`  build ok in ${Math.round((Date.now() - t0) / 1000)}s, bundle ${stat?.size ?? 0} bytes, markers: ${markers.join(",") || "NONE"}`);
  return { seconds: Math.round((Date.now() - t0) / 1000), markers };
}

async function startRuntime() {
  await buildWeb();
  log("starting isolated preview runtime (fresh SQLite, own port) ...");
  runtime = await startManagedRuntime({ reset: true });
  baseUrl = runtime.baseUrl;
  store("runtime.json", {
    baseUrl, gitHead: gitHead(), mode: "LOCAL_RUNTIME", reset: true, startedAt: new Date().toISOString(),
    measuredBundle: (() => {
      const bundle = join(REPO_ROOT, "apps", "web", "dist", "web", "src", "main.bundle.js");
      const st = existsSync(bundle) ? statSync(bundle) : null;
      return st ? { mtime: st.mtime.toISOString(), bytes: st.size } : null;
    })(),
  });
  log(`runtime ${baseUrl}`);
}

async function startChrome() {
  chrome = await launchChrome();
  page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  page.cdp.on("Network.requestWillBeSent", (p) => {
    if (p.request.method === "GET" || p.request.method === "OPTIONS") return;
    if (p.request.url.includes("/api/")) apiWrites.push(`${p.request.method} ${p.request.url.replace(baseUrl, "")}`);
  });
  chrome.cdp.on?.("disconnect", () => log("  CDP disconnected"));
  await page.cdp.send("Page.enable").catch(() => {});
  // Harness fix: Edit>Delete raises window.confirm. An unhandled native dialog
  // blocks the renderer, which is what timed out Input.dispatchKeyEvent and
  // aborted the stage24a phase. The dialog is recorded as the activation
  // evidence and dismissed with accept:false, so no destructive path is ever
  // confirmed by the audit.
  page.cdp.on("Page.javascriptDialogOpening", (p) => {
    nativeDialogs.push({ type: p.type, message: String(p.message ?? "").replace(/\s+/g, " ").slice(0, 90) });
    page.cdp.send("Page.handleJavaScriptDialog", { accept: false, promptText: "" }).catch(() => {});
  });
  page.cdp.on("Runtime.exceptionThrown", (p) => {
    store("fatal.txt", `PAGE_EXCEPTION ${p.exceptionDetails?.exception?.description ?? p.exceptionDetails?.text}`);
  });
}

async function login(persona = process.env.PROBE_PERSONA || "Planner") {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  await sleep(700);
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((r) => r.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "personas after logout");
  }
  const clicked = await page.evaluate(`(() => {
    const b = [...document.querySelectorAll("form button")].find((x) => (x.textContent || "").trim().startsWith(${JSON.stringify(persona)}));
    if (!b) return false;
    b.click();
    return true;
  })()`);
  if (!clicked) throw new Error(`PERSONA_BUTTON_MISSING: ${persona}`);
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project list", 30000);
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(1200);
}

async function stopAll() {
  try { await chrome?.stop?.(); } catch {}
  try { await runtime?.stop?.(); } catch {}
}
process.on("exit", () => { void stopAll(); });

/* -------------------------------------------------------------- page helpers */

async function press(key, code, keyCode, modifiers = 0, settle = 420) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers });
  await sleep(70);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers });
  await sleep(settle);
}

async function pressCombo(combo) {
  await press(combo.key, combo.code, combo.windowsVirtualKeyCode, combo.modifiers);
}

const snapshot = () =>
  page.evaluate(`(() => {
    const a = document.activeElement;
    const label = (el) => {
      if (!el) return "";
      const inner = el.querySelector ? el.querySelector(".cp-menubar-item-label") : null;
      return ((inner ? inner.textContent : el.textContent) || "").trim().slice(0, 60);
    };
    return JSON.stringify({
      lang: document.documentElement.lang || "(none)",
      dir: document.documentElement.dir || "(none)",
      focus: a ? a.tagName + "|" + (a.dataset.desktopCommand ?? a.dataset.desktopMenu ?? a.dataset.desktopMenuItem ?? a.dataset.shortcutId ?? a.id ?? "") + "|" + label(a) : null,
      // Harness fix: Help rows such as Edit > Find activate by moving the caret
      // into a filter field, which produces no dialog and no layout change, so
      // the earlier snapshot scored them as inert.
      focusEditable: a ? ["INPUT", "TEXTAREA", "SELECT"].includes(a.tagName) || a.isContentEditable === true : false,
      focusTarget: (!a ? null : (a.dataset.activityFilter !== undefined ? "[data-activity-filter]"
        : a.dataset.filterId !== undefined ? "[data-filter-id]"
        : a.getAttribute("role") === "searchbox" ? "[role=searchbox]"
        : a.tagName === "INPUT" ? "input[" + (a.type ?? "text") + "]" : a.tagName)),
      dialogs: [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset.desktopDialog ?? "dialog"),
      popups: [...document.querySelectorAll("[data-desktop-popup],[data-desktop-submenu-popup]")].filter((p) => !p.hidden).map((p) => p.dataset.desktopPopup ?? p.dataset.desktopSubmenuPopup),
      // Harness fix: a window row activates a workspace window, not a dialog, so
      // a probe that only watched dialogs called working commands inert.
      activeWindow: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
      openWindows: [...document.querySelectorAll("[data-window-tab]")].map((t) => t.dataset.windowTab + (t.getAttribute("aria-selected") === "true" ? "*" : "")),
      adminTab: document.querySelector("[data-admin-body]")?.dataset.adminActiveTab ?? null,
      /* Harness fix (KB-04, measured on gitHead 19dfd040b): the Activity Details pane switches
         tabs in place, and no channel read which one was showing. Edit > Assign > Activity Codes
         (K028, Alt-E, I, C) runs main.ts:3953-3963, whose whole effect is
         container.querySelector('[data-detail-tab="codes"]').click() - a tab switch and a focus
         move, so it cannot produce a dialog, a window, a drawer or a layout delta. The row's fresh
         record proved the instrument, not the product: the flyout opened, the live row read
         {id: "edit.assign.activity-codes", command: "tools.activity-codes", disabled: false}, the
         key recorder read [{key: "c", prevented: true}] - the shell took the key - and activation
         was empty, which the verdict rule can only report as FLYOUT_ONLY_NO_EXECUTION. The tab
         strip is now read the same way the admin tab is: the selected one, plus whether the
         documented target exists at all, which is the fact that separates "already there" from
         "the pane never renders that tab". */
      detailTab: document.querySelector('[data-detail-tab][aria-selected="true"]')?.dataset.detailTab ?? null,
      detailTabs: [...document.querySelectorAll("[data-detail-tab]")].map((t) => t.dataset.detailTab),
      surfaces: [...document.querySelectorAll("[data-reports-page],[data-exchange-page],[data-administration-page],[data-backup-page],[data-roles-page],[data-resources-page],[data-assignments-page],[data-documents-page],[data-expenses-page],[data-cost-page],[data-issues-page],[data-risks-page],[data-thresholds-page],[data-calendar-page],[data-progress-page],[data-tracking-page],[data-fb-page],[data-settings-page]")].map((p) => [...p.attributes].find((n) => /^data-.*-page$/.test(n.name))?.name ?? "page"),
      visibleRows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]:not([hidden])").length,
      // Harness fix: Undo/Redo act on the persisted column layout, which the earlier
      // snapshot could only see through a generic element-count delta. The visible
      // column count is the fact the layout history changes.
      columnCount: document.querySelectorAll("#cp-activity-grid thead th[data-column-id]").length,
      // Harness fix: several File/Tools commands (Print, Interchange, Schedule,
      // Formula, Reference) reveal a tool drawer rather than opening a dialog or
      // switching a window. With no drawer channel the probe could not see them.
      // The label is the drawer's own identity: the earlier version appended the
      // first heading inside it, which read as a false command name ("Add
      // activity") when the Schedule drawer was opened.
      drawers: [...document.querySelectorAll("[data-tools-drawer],[data-wbs-drawer],[data-nav-flyout]")].filter((d) => !d.hidden).map((d) => (d.hasAttribute("data-tools-drawer") ? "tools" : d.hasAttribute("data-wbs-drawer") ? "wbs" : d.hasAttribute("data-nav-flyout") ? "nav" : (d.id || "drawer"))),
      // Harness fix: Help > Local Help (and any future row that hands the user a
      // separate document) shows nothing in this page's DOM. The stub installed
      // at boot records the URL the command asked the browser to open, so the row
      // is measured on its real effect instead of scoring as inert.
      opens: [...(window.__cubiOpenCalls ?? [])],
      // Harness fix: Cut/Copy/Paste/Delete report themselves through the
      // activity-operation notice, which the earlier snapshot could not see, so
      // executed commands were scored as inert.
      opNotice: (document.querySelector("[data-activity-operation-notice]")?.textContent || "").trim().slice(0, 90) + "|" + (document.querySelector("[data-activity-operation-notice]")?.dataset.state ?? ""),
      // Harness fix: Help's Edit rows are documented on a selected activity, so
      // the probe has to know whether a selection is actually in place.
      selectedRows: document.querySelectorAll('#cp-activity-grid tbody tr[data-activity-id][aria-selected="true"]').length,
      selectedId: document.querySelector('#cp-activity-grid tbody tr[data-activity-id][aria-selected="true"]')?.dataset.activityId ?? null,
      // Harness fix: a command can also show itself by moving the caret into a
      // grid row (Find Next focuses the row it selected), which the earlier
      // editable-control channel could not see.
      focusRowId: a?.closest?.('#cp-activity-grid tbody tr[data-activity-id]')?.dataset.activityId ?? null,
      notice: (document.querySelector(".cp-notice, [data-desktop-notice], .cp-status-line")?.textContent || "").trim().slice(0, 90),
      dirty: (document.querySelector("[data-unsaved], .is-dirty")?.textContent || "").trim().slice(0, 60),
      // Harness fix: Ctrl+P reaches window.print(), which leaves no trace a
      // snapshot can see, so the call is counted through a stub installed once
      // after boot instead of scoring a working command as inert.
      printCalls: window.__cubiPrintCalls ?? 0,
      // Harness fix: the View rows Help documents change layout, scale, chrome
      // visibility and WBS expansion rather than opening a dialog, and none of
      // those channels were read, so executed commands scored as inert.
      layout: {
        // Harness fix: the unscoped [data-top-layout] / [data-bottom-layout] selectors
        // also match the two empty-valued <select> controls inside
        // renderLayoutOptionsDialog, and that dialog comes earlier in document order,
        // so every layout reading was "" and a View row that really changed the pane
        // (Alt+V, H -> Show on Bottom) scored as an inert chord. Read the applied
        // layout off the surfaces that carry it: main.cp-main and section.cp-p6-split.
        top: document.querySelector("section.cp-p6-split[data-top-layout]")?.dataset.topLayout ?? null,
        bottom: document.querySelector("main.cp-main[data-bottom-layout]")?.dataset.bottomLayout ?? null,
        layoutDialog: {
          top: document.querySelector(".cp-layout-options-dialog [data-top-layout]")?.value ?? null,
          bottom: document.querySelector(".cp-layout-options-dialog [data-bottom-layout]")?.value ?? null,
        },
        detailsHidden: document.querySelector("#cp-details")?.hasAttribute("hidden") ?? null,
        detailsCollapsed: document.querySelector("[data-details-collapsed]")?.dataset.detailsCollapsed ?? null,
        timescale: (() => { const ax = document.querySelector(".cp-gantt-axis"); return ax ? [ax.dataset.timescaleLines, ax.dataset.timescaleFormat, ax.dataset.timescaleInterval, ax.dataset.timescaleType].join(",") : null })(),
        ticks: document.querySelectorAll("[data-gantt-tick]").length,
        collapsedBranches: document.querySelectorAll('[data-wbs-toggle][aria-expanded="false"]').length,
        ganttHidden: document.querySelector("#cp-gantt")?.hasAttribute("hidden") ?? null,
        chrome: { ...document.documentElement.dataset },
        lineNumbers: document.querySelectorAll("[data-line-number], .cp-p6-row-number").length,
        // Harness fix (toolbar rows scored inert): the toolbar menus reorder buttons,
        // restyle a family, add a group separator or hide a button. None of those show
        // up as an innerHTML length delta - moving "Refresh" between "Baselines" and
        // "Import / Export" rewrites the same characters - so the rail's own model is
        // read instead: which families are shown, in which order, with which style.
        rail: {
          families: [...document.querySelectorAll("[data-tool-family]")].map((f) => f.dataset.toolFamilyId ?? f.dataset.toolFamily ?? "?").join(","),
          buttons: [...document.querySelectorAll("[data-tool-rail-button]")].map((b) => (b.dataset.toolFamilyId ?? "?") + ":" + (b.dataset.toolCommandId ?? "?")).join(","),
          styles: [...document.querySelectorAll("[data-tool-rail-button]")].map((b) => b.dataset.toolStyle ?? "?").join(","),
          // Harness fix (rename rows scored inert): a renamed button keeps its command id,
          // family and style, so none of the channels above move when the label changes -
          // the only thing the user sees change is the caption. The rail's own text is read
          // here so Rename/Reset have an observable result.
          labels: [...document.querySelectorAll("[data-tool-rail-button]")].map((b) => (b.textContent || "").trim().replace(/[,，]/g, " ").replace(/\s+/g, " ").slice(0, 22)).join(","),
          // Harness fix (rename still scored inert after the channel above): a rail family in
          // "icon" style renders no text node at all - workspace-toolbar-view.ts:104 emits the
          // caption span only when family.style !== "icon", and line 105 carries the same
          // string in aria-label. So textContent is empty for an icon rail and a rename cannot
          // move it. aria-label is the caption the accessibility tree and the tooltip show,
          // which is what a user actually perceives, so the keyed caption is measured too.
          captions: [...document.querySelectorAll("[data-tool-rail-button]")].map((b) => (b.dataset.toolFamilyId ?? "?") + ":" + (b.dataset.toolCommandId ?? "?") + "=" + ((b.getAttribute("aria-label") || b.textContent || "").trim().replace(/[,，]/g, " ").replace(/\s+/g, " ").slice(0, 22))).join(","),
          hidden: document.querySelectorAll("[data-tool-rail-button][data-tool-hidden], .cp-tool-btn[style*='display: none']").length,
          separators: document.querySelectorAll("[data-tool-separator], .cp-tool-separator").length,
          locked: document.querySelector("[data-tool-rail]")?.dataset.toolbarsLocked ?? null,
          // Harness fix (toggle-lock scored inert): no element carries a lock dataset
          // attribute, so the channel above can never move. The product exposes the
          // locked state by swapping the rail menu's own icon - workspace-toolbar-view.ts:158
          // renders workspaceIcon(locked ? "lock" : "settings") inside
          // [data-tool-rail-menu] - which is what a user sees, so that is what is measured.
          lock_icon: document.querySelector("[data-tool-rail-menu] [data-cp-icon]")?.dataset?.cpIcon ?? null,
        },
        elementCount: document.querySelectorAll("*").length
      }
    });
  })()`);

/**
 * Watches the key events the page actually receives. The recorder listens on
 * window in the bubble phase, which runs after the shell's own handlers, so
 * `prevented` reports what the shell decided rather than the initial state.
 */
async function armKeyRecorder() {
  await page.evaluate(`(() => {
    window.__cubiKeys = [];
    if (!window.__cubiKeysArmed) {
      window.__cubiKeysArmed = true;
      window.addEventListener("keydown", (event) => {
        if (window.__cubiKeysRecording !== true) return;
        window.__cubiKeys.push({ key: event.key, alt: event.altKey, prevented: event.defaultPrevented });
      }, false);
    }
    window.__cubiKeysRecording = true;
    return true;
  })()`);
}

async function readKeyRecorder() {
  const keys = JSON.parse(await page.evaluate(`(() => {
    window.__cubiKeysRecording = false;
    return JSON.stringify(window.__cubiKeys ?? []);
  })()`));
  return keys;
}

async function snap() {
  return JSON.parse(await snapshot());
}

async function focusShell() {
  return page.evaluate(`(() => {
    const shell = document.querySelector("[data-desktop-shell]");
    const b = [...(shell ? shell.querySelectorAll("[data-desktop-command],[data-desktop-menu]") : [])].find((i) => i.getClientRects().length > 0 && !i.disabled);
    if (!b) return false;
    b.focus();
    return document.activeElement === b;
  })()`);
}

async function closeEverything() {
  await press("Escape", "Escape", 27, 0, 220);
  await press("Escape", "Escape", 27, 0, 220);
  // Harness fix: Escape closes menus and dialogs but not the tool drawers, which
  // are dismissed through their own close buttons. A drawer left open by one
  // command hid the drawer delta of the next one, so F9 (Schedule) measured as
  // "state changed, nothing attributed" only because the Schedule drawer was
  // already open from the previous probe. Clicking the app's own controls keeps
  // the reset on a real user path instead of forcing attributes in the DOM.
  await page.evaluate(`(() => {
    [...document.querySelectorAll("[data-tools-close],[data-wbs-drawer-close]")]
      .filter((b) => !b.closest("[hidden]"))
      .forEach((b) => b.click());
    return true;
  })()`);
  await sleep(180);
}

/**
 * Harness fix: the cascade sweep pressed 114 sequences against one live
 * workspace, and an early View row changes the workspace permanently (Show on
 * Top replaces the Gantt, Collapse All folds the tree, Bottom Layout hides the
 * timescale). Every later row was then measured from that drifted state, so a
 * command whose only effect is on the Gantt produced a zero delta and was
 * scored as inert. stage27 showed exactly this: from Alt-V, W onward the Gantt
 * read null in the pre-state of the following rows. The phase now records the
 * state it started in and reloads the workspace whenever a press moved away
 * from it, so every row is measured against the same documented baseline.
 */
let PHASE_BASELINE = null;
let BASELINE_RESETS = 0;

/**
 * Harness fix (toolbar rows could not be executed safely): the toolbar menus write a
 * user- and project-scoped browser preference (main.ts:3657 saveToolbarConfig ->
 * workspace-toolbar-config.ts:264 writeToolbarConfig), and a reload keeps it, so
 * resetToBaseline() could not undo Hide Button, Move Down, Reset Toolbar or Reset All
 * Toolbars. Executing them meant measuring the later surfaces on a rail the previous row
 * had already changed, which is why the earlier run withheld them and recorded 3/31.
 * The preference map is now snapshotted before a toolbar surface and restored after every
 * executed row, so each row is measured from the same default toolbar model and the whole
 * menu becomes testable without leaving the audit workspace modified.
 */
async function snapshotToolbarPrefs() {
  return await page.evaluate(`(() => JSON.stringify(
    Object.fromEntries(Object.keys(localStorage).filter((k) => /toolbar/i.test(k)).map((k) => [k, localStorage.getItem(k)]))
  ))()`);
}

async function restoreToolbarPrefs(snapshot) {
  if (!snapshot) return false;
  await page.evaluate(`(() => {
    const saved = ${JSON.stringify(snapshot)};
    for (const k of Object.keys(localStorage).filter((x) => /toolbar/i.test(x))) localStorage.removeItem(k);
    for (const [k, v] of Object.entries(JSON.parse(saved))) localStorage.setItem(k, v);
    return true;
  })()`);
  await page.navigate(`${baseUrl}/app?view=live&project=${PROJECT}`, "#cp-activity-grid tbody tr[data-activity-id]", "toolbar prefs restored");
  await sleep(900);
  await armPrintStub();
  await focusShell();
  return true;
}

const baselineFingerprint = (s) => JSON.stringify([
  s.layout?.top ?? "", s.layout?.bottom ?? "", String(s.layout?.detailsHidden),
  String(s.layout?.timescale), String(s.layout?.ganttHidden), s.layout?.collapsedBranches ?? 0,
  (s.drawers ?? []).join(","), s.activeWindow ?? null,
]);
async function noteBaseline() {
  await focusShell();
  PHASE_BASELINE = await snap();
  return PHASE_BASELINE;
}
/** What the page currently offers the baseline wait, in the few fields that explain a miss. */
async function gridState() {
  return JSON.parse(await page.evaluate(`(() => JSON.stringify({
    ready: document.readyState,
    href: location.href.slice(0, 90),
    grid: Boolean(document.querySelector("#cp-activity-grid")),
    rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
    trs: document.querySelectorAll("#cp-activity-grid tbody tr").length,
    tabs: [...document.querySelectorAll("[data-window-tab]")].map((t) => t.dataset.windowTab + (t.getAttribute("aria-selected") === "true" ? "*" : "")),
    active: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    top: document.querySelector("section.cp-p6-split[data-top-layout]")?.dataset.topLayout ?? null,
    bottom: document.querySelector("main.cp-main[data-bottom-layout]")?.dataset.bottomLayout ?? null,
    dialogs: [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset.desktopDialog ?? "dialog").slice(0, 3),
  }))()`));
}
/**
 * Diagnostic read, taken only on the stall path of resetToBaseline. A grid that comes back with rows
 * but none of them activities says nothing in gridState's four counters, and that silence ended two
 * sweeps; this names the rows that ARE there, which surface they belong to, and whether the grid is
 * even on screen. It measures nothing a row is graded on.
 */
async function gridDiag() {
  return JSON.parse(await page.evaluate(`(() => {
    const grid = document.querySelector('#cp-activity-grid');
    const rows = [...(grid ? grid.querySelectorAll('tbody tr') : [])].slice(0, 3);
    return JSON.stringify({
      row_attrs: rows.map((t) => [...t.attributes].map((a) => a.name + '=' + String(a.value).slice(0, 26)).join(' ')),
      row_cells: rows.map((t) => [...t.children].slice(0, 3).map((c) => (c.textContent || '').trim().slice(0, 20)).join('|')),
      tables: [...document.querySelectorAll('table[id]')].filter((e) => e.querySelector('tbody > tr')).map((e) => e.id + ':' + e.querySelectorAll('tbody > tr').length).slice(0, 8),
      grid_visible: Boolean(grid && grid.offsetParent),
      grid_text: String(grid ? grid.textContent : '').trim().slice(0, 120),
      activity_ids_anywhere: document.querySelectorAll('[data-activity-id]').length,
      window_tabs: [...document.querySelectorAll('[data-window-tab]')].map((t) => t.dataset.windowTab + (t.getAttribute('aria-selected') === 'true' ? '*' : '')),
    });
  })()`));
}
/**
 * Recovery for the stall attempt 7 diagnosed: the reload comes back with WBS band rows and no
 * activities at all (diag row_attrs data-wbs-collapsed="true", activity_ids_anywhere: 0), because a
 * collapsed branch survives the navigation. Each collapsed band renders its own expander -
 * workspace-view.ts:7543 paints button.cp-p6-wbs-toggle with "+" inside the row - so the tree is
 * brought back the way a user brings it back, one branch per round, nested branches included. Only
 * the stall path calls this; a row is still measured from the snapshot its own setup pins.
 */
async function expandPersistedBranches() {
  const clicked = await page.evaluate(`(() => {
    const out = [];
    for (let round = 0; round < 6; round += 1) {
      const btn = document.querySelector('#cp-activity-grid tbody tr[data-wbs-collapsed="true"] [data-wbs-toggle]');
      if (!btn) break;
      out.push(String(btn.getAttribute('data-wbs-toggle') || '').slice(0, 24));
      btn.click();
    }
    return out;
  })()`);
  await sleep(700);
  return clicked;
}
/** Polls gridState until the activity grid has rows, or the budget runs out. Never throws. */
async function waitGridRows(budgetMs) {
  const deadline = Date.now() + budgetMs;
  let seen = await gridState();
  while (!seen.rows && Date.now() < deadline) {
    await sleep(300);
    seen = await gridState();
  }
  return seen;
}
async function resetToBaseline() {
  if (!PHASE_BASELINE) return snap();
  const now = await snap();
  if (baselineFingerprint(now) === baselineFingerprint(PHASE_BASELINE)) return now;
  BASELINE_RESETS += 1;
  /* Harness fix (KB-04): the reload's grid wait is a precondition, and one blind 20-second poll on
     it ended two full English sweeps (stage47 attempt 2 and attempt 4 both died with
     "PHASE_ERROR en: Error: WAIT_TIMEOUT: baseline reset" from this line, the second one 25 minutes
     into the phase). The wait says nothing about the row it was about to measure, so a death here
     costs the sweep and publishes no finding. Two things change: the page's actual state is read and
     carried into the message, and the window the grid lives in is brought forward the same way
     ensureRowSelection does, because a background window keeps its rows out of the DOM. Neither
     touches what a row is graded on - the snapshot afterwards is the same snap() the phase already
     compared against. */
  await page.navigate(`${baseUrl}/app?view=live&project=${PROJECT}`, null, "baseline reset");
  let grid = await waitGridRows(20000);
  let recovered = null;
  let expanded = null;
  if (!grid.rows) {
    recovered = await activateGridWindow();
    grid = await waitGridRows(20000);
    if (!grid.rows) {
      expanded = await expandPersistedBranches();
      grid = await waitGridRows(20000);
    }
    if (!grid.rows) {
      await page.navigate(`${baseUrl}/app?view=live&project=${PROJECT}`, null, "baseline reset retry");
      grid = await waitGridRows(45000);
    }
  }
  if (!grid.rows) throw new Error(`WAIT_TIMEOUT: baseline reset (page=${JSON.stringify(grid)} window=${JSON.stringify(recovered)} expanded=${JSON.stringify(expanded)} diag=${JSON.stringify(await gridDiag())})`);
  await sleep(1500);
  // The print/window.open stubs die with the page, and a reset must not silently
  // turn a working Print or Local Help row back into an inert one.
  await armPrintStub();
  await focusShell();
  return snap();
}

/**
 * Compares two comma-separated rail lists and names the difference instead of
 * dumping both (the rail carries 60+ ids; a matrix cell cannot hold them).
 */
function shortDelta(before, after) {
  const a = String(before ?? "").split(",").filter(Boolean);
  const b = String(after ?? "").split(",").filter(Boolean);
  const removed = a.filter((x) => !b.includes(x));
  const added = b.filter((x) => !a.includes(x));
  if (!removed.length && !added.length && a.length === b.length) return "reordered";
  return `${removed.length ? "-" + removed.join("/") : ""}${removed.length && added.length ? " " : ""}${added.length ? "+" + added.join("/") : ""}`;
}

/**
 * Every observable way a command can show that it ran. Dialog- and API-only
 * detection was the harness blindness that scored working rows as inert, so the
 * list covers windows, tabs, surfaces, grid state and the notices the app
 * renders for Edit operations.
 */
function activationReasons(before, after, dialogs = [], withMenu = null) {
  const reasons = [];
  if (after.dialogs.length > before.dialogs.length) reasons.push("dialog");
  if (dialogs.length > 0) reasons.push(`native-dialog:${dialogs.map((d) => d.type).join("/")}`);
  // Harness fix: a flyout opening is the whole documented behaviour of a submenu
  // parent row (Edit > Add, Edit > Assign, Tools > Reports), and with no channel
  // for it those rows scored as inert even when the child flyout appeared. The
  // comparison is against the snapshot taken with the top menu already open, so
  // the menu popup itself cannot be mistaken for a submenu.
  const menuPopups = new Set((withMenu?.popups ?? before.popups ?? []).filter(Boolean));
  const newPopups = (after.popups ?? []).filter((p) => p && !menuPopups.has(p));
  // Harness fix: a submenu flyout carries a dotted id ("edit.assign"); a bare id
  // is another top-level menu opening. Under the Alt-held order the shell's
  // top-level mnemonic wins, so Alt-V, H opened Help instead of running Show on
  // Bottom. Counting that as this row's execution credited rows that never ran;
  // it is recorded as menu-switch and excluded from the executed test.
  const flyouts = newPopups.filter((p) => String(p).includes("."));
  const switches = newPopups.filter((p) => !String(p).includes("."));
  if (flyouts.length) reasons.push(`submenu-open:${flyouts.join(",")}`);
  if (switches.length) reasons.push(`menu-switch:${switches.join(",")}`);
  if (after.activeWindow !== before.activeWindow) reasons.push("active-window");
  if (after.adminTab && after.adminTab !== before.adminTab) reasons.push("admin-tab");
  /* Harness fix (KB-04): a details-tab switch is an execution. See the snapshot channel: K028's
     command only moves the Activity Details pane, so with no tab channel a key the shell consumed
     (prevented: true) had nothing to show and the row was graded on the instrument's blind spot. */
  if ((after.detailTab ?? null) !== (before.detailTab ?? null)) {
    reasons.push(`detail-tab:${before.detailTab ?? "none"}->${after.detailTab ?? "none"}`);
  }
  if (JSON.stringify(after.surfaces) !== JSON.stringify(before.surfaces)) reasons.push("surface");
  if (JSON.stringify(after.openWindows) !== JSON.stringify(before.openWindows)) reasons.push("window-strip");
  const beforeDrawers = before.drawers ?? [];
  const afterDrawers = after.drawers ?? [];
  const openedDrawers = afterDrawers.filter((d) => !beforeDrawers.includes(d));
  const closedDrawers = beforeDrawers.filter((d) => !afterDrawers.includes(d));
  // Revealing a drawer and hiding one are different outcomes; the earlier single
  // "drawer" reason could not tell them apart, so a stale drawer closing under a
  // key that ran nothing else still read as an execution.
  if (openedDrawers.length) reasons.push(`drawer-open:${openedDrawers.join("/")}`);
  else if (closedDrawers.length) reasons.push(`drawer-close:${closedDrawers.join("/")}`);
  else if (JSON.stringify(afterDrawers) !== JSON.stringify(beforeDrawers)) reasons.push("drawer-changed");
  const newOpens = (after.opens ?? []).slice((before.opens ?? []).length);
  if (newOpens.length) reasons.push(`new-tab:${newOpens[newOpens.length - 1]}`);
  if (after.visibleRows !== before.visibleRows) reasons.push("row-visibility");
  // Harness fix: Undo/Redo restore a persisted layout revision, and the visible
  // effect of that is the column set. With no channel for it K121 could only show up
  // as an unattributed node-count delta, which reads as an inert chord.
  if ((after.columnCount ?? null) !== (before.columnCount ?? null)) {
    reasons.push(`columns:${before.columnCount}->${after.columnCount}`);
  }
  // Harness fix: Find Next moves the selection to the next matching row and
  // nothing else, so with no selection channel a working Alt-E, N / F3 read as
  // inert (K036) or as an unattributed state change (K128).
  if ((after.selectedId ?? null) !== (before.selectedId ?? null) || (after.selectedRows ?? 0) !== (before.selectedRows ?? 0)) {
    reasons.push(`selection:${before.selectedId ?? "none"}->${after.selectedId ?? "none"}(${after.selectedRows ?? 0})`);
  }
  if ((after.focusRowId ?? null) && after.focusRowId !== before.focusRowId) reasons.push(`focus-into-row:${after.focusRowId}`);
  if (after.notice !== before.notice) reasons.push("notice");
  if (after.opNotice !== before.opNotice) reasons.push("operation-notice");
  if (after.dirty !== before.dirty) reasons.push("dirty");
  if ((after.printCalls ?? 0) > (before.printCalls ?? 0)) reasons.push("print-call");
  // Harness fix: placing the caret in an editable field is how Help's Find rows
  // execute, and it left no observable trace before.
  if (after.focus !== before.focus && after.focusEditable === true && before.focusEditable !== true && after.focusTarget) {
    reasons.push(`focus-into-control:${after.focusTarget}`);
  }
  const beforeRail = before.layout?.rail ?? null;
  const afterRail = after.layout?.rail ?? null;
  if (beforeRail && afterRail) {
    if (beforeRail.buttons !== afterRail.buttons) {
      reasons.push(`rail-buttons:${shortDelta(beforeRail.buttons, afterRail.buttons)}`);
    }
    if (beforeRail.families !== afterRail.families) reasons.push(`rail-families:${shortDelta(beforeRail.families, afterRail.families)}`);
    if (beforeRail.styles !== afterRail.styles) reasons.push(`rail-style:${shortDelta(beforeRail.styles, afterRail.styles)}`);
    if (beforeRail.labels !== afterRail.labels) reasons.push(`rail-labels:${shortDelta(beforeRail.labels, afterRail.labels)}`);
    // A rename in an icon-style rail moves only this channel (see the snap comment): the
    // caption is carried by aria-label because line 104 skips the text span.
    if (beforeRail.captions !== afterRail.captions) reasons.push(`rail-captions:${shortDelta(beforeRail.captions, afterRail.captions)}`);
    if (beforeRail.separators !== afterRail.separators) reasons.push(`rail-separators:${beforeRail.separators}->${afterRail.separators}`);
    if (beforeRail.locked !== afterRail.locked) reasons.push(`rail-locked:${beforeRail.locked}->${afterRail.locked}`);
    // The locked state is only ever rendered as this icon swap, so the swap is the delta.
    if (beforeRail.lock_icon !== afterRail.lock_icon) reasons.push(`rail-lock-icon:${beforeRail.lock_icon}->${afterRail.lock_icon}`);
  }
  const beforeLayout = before.layout ?? {};
  const afterLayout = after.layout ?? {};
  const layoutKeys = ["top", "bottom", "detailsHidden", "detailsCollapsed", "timescale", "ticks", "collapsedBranches", "ganttHidden", "lineNumbers"];
  // Node-count growth only counts when no menu or dialog churned, otherwise the
  // flyout the probe itself opened would read as an executed command.
  const quietSurfaces = JSON.stringify(after.popups) === JSON.stringify(before.popups)
    && JSON.stringify(after.dialogs) === JSON.stringify(before.dialogs);
  const nodeDelta = (after.layout?.elementCount ?? 0) - (before.layout?.elementCount ?? 0);
  if (before.layout && after.layout && quietSurfaces && Math.abs(nodeDelta) >= 2) {
    reasons.push(`dom-structure:${before.layout.elementCount}->${after.layout.elementCount}`);
  }
  const changed = layoutKeys.filter((k) => beforeLayout[k] !== afterLayout[k]);
  if (changed.length) reasons.push(`layout:${changed.map((k) => `${k}:${beforeLayout[k]}->${afterLayout[k]}`).join(",")}`);
  const beforeChrome = beforeLayout.chrome ?? {};
  const afterChrome = afterLayout.chrome ?? {};
  const chromeKeys = [...new Set([...Object.keys(beforeChrome), ...Object.keys(afterChrome)])].filter((k) => k.startsWith("chrome") && beforeChrome[k] !== afterChrome[k]);
  if (chromeKeys.length) reasons.push(`chrome:${chromeKeys.map((k) => `${k}:${beforeChrome[k]}->${afterChrome[k]}`).join(",")}`);
  return reasons;
}

/** Rows of the open submenu flyout that answer to `letter`. */
async function readFlyoutRows(letter) {
  return JSON.parse(await page.evaluate(`(() => {
    const p = document.querySelector("[data-desktop-submenu-popup]:not([hidden])");
    if (!p) return "[]";
    const rows = [...p.querySelectorAll("[data-desktop-item],[data-desktop-submenu-trigger]")].filter((i) => i.closest("[data-desktop-popup],[data-desktop-submenu-popup]") === p).map((i) => ({
      id: i.dataset.desktopItem ?? i.dataset.desktopSubmenuTrigger ?? null,
      access: i.dataset.desktopItemAccess ?? null,
      command: i.dataset.desktopCommand ?? null,
      window: i.dataset.desktopWindow ?? null,
      disabled: i.hasAttribute("disabled") || i.getAttribute("aria-disabled") === "true",
      label: ((i.querySelector(".cp-menubar-item-label")?.textContent ?? i.textContent) || "").trim().slice(0, 50),
      /** The gating condition the app itself shows - section 3 makes an unexplained
          inactive row a defect, so the matrix has to read it from the live DOM. */
      reason: (i.getAttribute("title") || i.querySelector(".cp-menubar-item-reason")?.textContent || "").trim().slice(0, 90),
    }));
    /* "*" dumps every row of the open flyout: two rows gated by the same capability
       (Resources vs Predecessors) must agree, and a per-letter filter hides that. */
    return JSON.stringify(${JSON.stringify(letter)} === "*" ? rows : rows.filter((i) => i.access === ${JSON.stringify(letter)}));
  })()`));
}

/**
 * Move the Activity Details pane off the tab a three-key row is about to select, through that tab's
 * own button. Extracted from nestedProbe (KB-04, instrument defect 7) because the family leg of the
 * same measurement needs the identical precondition: stage47's assign phase read
 * `Alt-E, I, C: flyout=true rows=5 this=edit.assign.activity-codes ran=nothing` while the cascade's
 * nested probe read `detail-tab:general->codes` for the same sequence, and the only difference between
 * the two legs is that the nested probe vacated the Codes tab first. Graded from a pane that already
 * shows the tab, the press can only produce a zero delta, so the leg has to move the pane or it is not
 * measuring the same thing.
 */
async function vacateDetailTab(vacateTab) {
  const read = JSON.parse(await page.evaluate(`(() => {
    const tabs = [...document.querySelectorAll("[data-detail-tab]")];
    const ids = tabs.map((t) => t.dataset.detailTab);
    const activeOf = () => (document.querySelector('[data-detail-tab][aria-selected="true"]')?.dataset.detailTab ?? null);
    const active = activeOf();
    const target = tabs.find((t) => t.dataset.detailTab === ${JSON.stringify(vacateTab.tab)});
    if (!target) return JSON.stringify({ wants: ${JSON.stringify(vacateTab.tab)}, lands: ${JSON.stringify(vacateTab.lands)},
      lands_present: ids.includes(${JSON.stringify(vacateTab.lands)}), present: false, tabs: ids, active_before: active, clicked: false });
    target.click();
    return JSON.stringify({ wants: ${JSON.stringify(vacateTab.tab)}, lands: ${JSON.stringify(vacateTab.lands)},
      lands_present: ids.includes(${JSON.stringify(vacateTab.lands)}), present: true, tabs: ids, active_before: active,
      active_after: activeOf(), clicked: true });
  })()`));
  await sleep(250);
  return read;
}

/**
 * Probes a three-key Help sequence (Alt-E, I, R): menu letter, then the submenu
 * trigger letter, then the nested letter. The third key is measured rather than
 * inferred, because Help documents fourteen rows this way.
 */
async function nestedProbe(menuLetter, firstLetter, nestedLetter, rotateAway = null, vacateTab = null) {
  apiWrites = [];
  nativeDialogs = [];
  /* Harness fix (ordering): the earlier version selected a row and then reset the
     workspace, so the selection the Help rows require was thrown away and the
     activation diff was taken against a snapshot that still contained the
     selection's own state change. Same order as probeCombo now: baseline, then the
     precondition, then the snapshot the chord is measured from. */
  await resetToBaseline();
  const selection = process.env.NO_SELECT ? null : await ensureRowSelection();
  await focusShell();
  // KB-04: same rule as cascadeProbe - the rotation is part of this row's baseline, so it is
  // applied after resetToBaseline() and read into the snapshot the sequence is graded against.
  const rotatedTo = rotateAway ? await rotateAwayFromWindow(rotateAway) : null;
  /* Harness fix (KB-04): a row whose whole documented effect is a details-tab switch needs the pane
     to sit somewhere else first, and the reading has to say whether the documented tab exists at
     all. Edit > Assign > Activity Codes (K028, Alt-E, I, C) runs apps/web/src/main.ts:3953-3963,
     whose body is container.querySelector('[data-detail-tab="codes"]').click(); measured from a
     pane already on Codes it can only produce a zero delta, and the stage47 record has exactly that
     shape - live row {command: "tools.activity-codes", disabled: false}, key recorder
     [{key: "c", prevented: true}], activation [] - so the row was graded FLYOUT_ONLY_NO_EXECUTION
     on an instrument that could not see the effect. Clicking the tab a user would click is the same
     class of precondition as the row selection above: a real control on the documented path,
     idempotent, applied before the snapshot the keys are graded against. */
  let tabPrecondition = null;
  if (vacateTab) tabPrecondition = await vacateDetailTab(vacateTab);
  const before = await snap();
  await press(menuLetter, `Key${menuLetter.toUpperCase()}`, LETTER[menuLetter], ALT, 500);
  let afterMenu = await snap();
  let menuAttempts = 1;
  /* Harness fix (K027 measurement instability): the shell re-renders after the
     baseline reset, so the first read sometimes landed before the open popup was in
     the DOM and the row was scored as a menu that never opened. Re-read after a
     settle, and only press the parent key a second time if the menu is genuinely
     closed. The retry count is recorded, so a divergent result stays traceable to
     the harness instead of being blamed on the product. */
  if (!(afterMenu.popups ?? []).length) {
    await sleep(400);
    afterMenu = await snap();
  }
  if (!(afterMenu.popups ?? []).length) {
    menuAttempts += 1;
    await focusShell();
    await press(menuLetter, `Key${menuLetter.toUpperCase()}`, LETTER[menuLetter], ALT, 500);
    await sleep(300);
    afterMenu = await snap();
  }
  await press(firstLetter, `Key${firstLetter.toUpperCase()}`, LETTER[firstLetter], 0, 500);
  let afterFirst = await snap();
  let flyoutOpen = (afterFirst.popups ?? []).some((p) => p.includes("."));
  if (!flyoutOpen && (afterFirst.popups ?? []).length) {
    await sleep(400);
    afterFirst = await snap();
    flyoutOpen = (afterFirst.popups ?? []).some((p) => p.includes("."));
  }
  const rows = await readFlyoutRows(nestedLetter);
  await armKeyRecorder();
  apiWrites = [];
  nativeDialogs = [];
  await press(nestedLetter, `Key${nestedLetter.toUpperCase()}`, LETTER[nestedLetter], 0, 700);
  const afterNested = await snap();
  const keys = await readKeyRecorder();
  const dialogs = [...nativeDialogs];
  const writes = [...apiWrites];
  await closeEverything();
  const activation = activationReasons(before, afterNested, dialogs);
  if (writes.length > 0) activation.push("api-write");
  /* the same rule as the two-key probe: another top-level menu popping up is
     not this nested row executing its command */
  const decisiveNested = activation.filter((r) => !r.startsWith("menu-switch"));
  return {
    sequence: `Alt-${menuLetter.toUpperCase()}, ${firstLetter.toUpperCase()}, ${nestedLetter.toUpperCase()}`,
    selection_precondition: selection,
    rotated_to: rotatedTo,
    tab_precondition: tabPrecondition,
    state_before: { active_window: before.activeWindow, open_windows: before.openWindows, admin_tab: before.adminTab, detail_tab: before.detailTab ?? null, detail_tabs: before.detailTabs ?? [], layout: before.layout ?? null },
    state_after: { active_window: afterNested.activeWindow, open_windows: afterNested.openWindows, admin_tab: afterNested.adminTab, detail_tab: afterNested.detailTab ?? null, detail_tabs: afterNested.detailTabs ?? [], layout: afterNested.layout ?? null },
    menu_opened_by_first_key: afterMenu.popups.length > 0,
    menu_key_attempts: menuAttempts,
    flyout_opened_by_second_key: flyoutOpen,
    popups_after_second_key: afterFirst.popups,
    rows_for_nested_key: rows,
    nested_key_record: keys,
    native_dialogs: dialogs,
    api_writes: writes,
    second_key_consumed: keys.some((k) => k.key.toLowerCase() === nestedLetter && k.prevented),
    command_executed: decisiveNested.length > 0,
    activation,
    verdict: decisiveNested.length > 0 ? `EXECUTED_${decisiveNested[0].toUpperCase().replace(/[^A-Z:-]/g, "")}`
      : activation.length > 0 ? "MENU_SWITCH_ONLY"
      : flyoutOpen ? "FLYOUT_ONLY_NO_EXECUTION" : "FLYOUT_NOT_OPENED",
  };
}

/**
 * Harness fix: a row whose target the workspace already holds changes nothing,
 * and a zero delta reads as an inert command. When the modelled row opens the
 * window that is already active, another open window is activated first so the
 * sequence is measured against a real transition instead of a satisfied baseline.
 */
async function rotateAwayFromWindow(targetWindow) {
  if (!targetWindow) return null;
  const switched = await page.evaluate(`(() => {
    const active = document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null;
    if (active !== ${JSON.stringify(targetWindow)}) return null;
    const tabs = [...document.querySelectorAll("[data-window-tab]")].filter((t) => t.dataset.windowTab !== ${JSON.stringify(targetWindow)});
    const other = tabs.find((t) => t.getAttribute("aria-selected") !== "true") ?? tabs[0];
    if (!other) return null;
    other.click();
    return other.dataset.windowTab;
  })()`);
  if (!switched) return null;
  await sleep(420);
  await closeEverything();
  return switched;
}

/** The window a probed row is modelled to open, if it opens one. */
function windowTargetOf(rows) {
  return (rows ?? []).find((r) => r.window)?.window ?? null;
}

/**
 * Put the activity grid's own window in front. Help documents the Edit rows against
 * a selected activity, and a window that is only in the background keeps its rows in
 * the DOM with their `aria-selected` state - so clicking one of them and reading the
 * selection back proves nothing about `state.selectedActivityId`, which the shell
 * clears when another window takes focus. Without this, a probe that followed a
 * command switching the active window (Assign Roles, Activity Codes) measured the
 * next gated row as disabled and reported a working command as broken.
 */
async function activateGridWindow() {
  const first = await page.evaluate(`(() => {
    const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]:not([hidden])");
    return { visible: Boolean(row && row.offsetParent), active: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null };
  })()`);
  if (first.visible) return { already: true, ...first };
  const clicked = await page.evaluate(`(() => {
    for (const name of ["project", "schedule"]) {
      const tab = [...document.querySelectorAll("[data-window-tab]")].find((t) => t.dataset.windowTab === name && t.getAttribute("aria-selected") !== "true");
      if (tab) { tab.click(); return name; }
    }
    return null;
  })()`);
  await sleep(600);
  const after = await page.evaluate(`(() => {
    const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]:not([hidden])");
    return { visible: Boolean(row && row.offsetParent), active: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null };
  })()`);
  return { already: false, clicked, before: first.active, after: after.active, grid_visible: after.visible };
}

/**
 * Help documents the Edit rows against a selected activity ("select the cell,
 * then Edit > Cut"). Without a selection the shell correctly greys them, so the
 * probe creates the precondition instead of reporting a product defect for a
 * state the user never reaches. Returns the id that is selected afterwards.
 */
async function ensureRowSelection(multi = false) {
  const windowState = await activateGridWindow();
  const picked = await page.evaluate(`(() => {
    const rows = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]:not([hidden])")];
    if (!rows.length) return null;
    const row = rows.find((r) => r.getAttribute("aria-selected") === "true") ?? rows[0];
    row.click();
    return row.dataset.activityId ?? null;
  })()`);
  await sleep(450);
  /* Harness fix (a range-gated row measured against one row): shift-click extends the selection
     through the grid's own handler, so a command documented on two activities is measured on the
     state Help describes instead of on a state the audit created. */
  let second = null;
  let secondDiag = null;
  if (multi) {
    /* The gate has two parts (workspace-desktop-shell.ts:778): at least two selected
       activities AND a relationship among them. A shift-click on an arbitrary neighbour can
       therefore still leave the row greyed for the second reason, which is not the state the
       Help sequence describes. Candidates are tried in grid order until the rail's own copy of
       the same command loses its disabled flag - the rail reads the same caps, so it is the
       product saying the precondition holds, not the audit asserting it. */
    const attempt = await page.evaluate(`(async () => {
      const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
      const pick = () => [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]:not([hidden])")];
      const firstId = ${JSON.stringify(picked ?? "")};
      const gated = () => {
        const b = document.querySelector('[data-tool-rail-button][data-tool-command-id="edit.unlink"]');
        return b ? b.hasAttribute("data-tool-disabled") || b.getAttribute("aria-disabled") === "true" : null;
      };
      const shift = (row) => {
        const rect = row.getBoundingClientRect();
        row.dispatchEvent(new MouseEvent("click", {
          bubbles: true, cancelable: true, view: window, shiftKey: true,
          clientX: Math.round(rect.left + 30), clientY: Math.round(rect.top + rect.height / 2),
        }));
      };
      const candidates = pick().filter((r) => r.dataset.activityId !== firstId).slice(0, 6);
      const tried = [];
      /* Harness fix (stage39: every candidate reported rows=1): the anchor click re-renders the grid,
         so the candidate element captured before it is detached by the time shift-click is dispatched,
         and the event lands on a node that is no longer in the document. Each attempt now re-resolves
         both rows by activity id, and falls back to the grid's own keyboard range extension
         (workspace-view.ts:1764, Shift+ArrowDown) when the mouse route still leaves one row. */
      for (const cand of candidates) {
        const wanted = cand.dataset.activityId ?? "?";
        const anchor = pick().find((r) => r.dataset.activityId === firstId) ?? pick()[0];
        anchor?.click();
        await sleep(260);
        const row = pick().find((r) => r.dataset.activityId === wanted);
        if (!row) { tried.push(wanted + ":detached"); continue; }
        shift(row);
        await sleep(320);
        let selected = pick().filter((r) => r.getAttribute("aria-selected") === "true").map((r) => r.dataset.activityId);
        let route = "shift-click";
        if (selected.length < 2) {
          row.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", code: "ArrowDown", shiftKey: true, bubbles: true, cancelable: true }));
          await sleep(320);
          selected = pick().filter((r) => r.getAttribute("aria-selected") === "true").map((r) => r.dataset.activityId);
          route = "shift-arrow";
        }
        tried.push(wanted + ":" + route + ":rows=" + selected.length + ":gate=" + gated());
        if (selected.length >= 2 && gated() === false) {
          return { second: wanted, selected, gate: "open", tried };
        }
      }
      const selected = pick().filter((r) => r.getAttribute("aria-selected") === "true").map((r) => r.dataset.activityId);
      return { second: null, selected, gate: "closed", tried };
    })()`, { awaitPromise: true });
    second = attempt?.second ?? null;
    secondDiag = JSON.stringify({ ...(attempt ?? {}), tried: (attempt?.tried ?? []).slice(0, 6) });
    await sleep(500);
  }
  const state = await snap();
  return { clicked: picked, multi_second_row: second, multi_diag: secondDiag, selected: state.selectedRows, selectedId: state.selectedId, active_window: state.activeWindow, window_precondition: windowState };
}

async function openShortcutsDialog() {
  await focusShell();
  await press("F1", "F1", 112);
  let open = await page.evaluate(`Boolean(document.querySelector(${JSON.stringify(DIALOG_SEL)}))`);
  const via = [];
  if (open) via.push("f1");
  else {
    await page.evaluate(`(() => { document.querySelector('[data-desktop-menu="help"]')?.click(); return true; })()`);
    await sleep(400);
    await page.evaluate(`(() => {
      const popup = document.querySelector('[data-desktop-popup="help"]');
      const row = [...(popup ? popup.querySelectorAll("button,[data-desktop-command]") : [])].find((b) => /shortcut|میانبر/i.test(b.textContent || ""));
      if (row) row.click();
      return Boolean(row);
    })()`);
    await sleep(600);
    open = await page.evaluate(`Boolean(document.querySelector(${JSON.stringify(DIALOG_SEL)}))`);
    if (open) via.push("help-menu-click");
  }
  return { open, via: via.join(">") || "none" };
}

async function dialogRows() {
  const raw = await page.evaluate(`(() => {
    const d = document.querySelector(${JSON.stringify(DIALOG_SEL)});
    if (!d) return "[]";
    return JSON.stringify([...d.querySelectorAll("[data-shortcut-row]")].map((r) => ({
      id: r.dataset.shortcutId ?? "",
      keys: (r.querySelector("kbd")?.textContent || "").trim(),
      label: (r.querySelector("td")?.textContent || "").trim().slice(0, 70),
      index: r.dataset.shortcutText ?? "",
      hidden: Boolean(r.hidden),
      unavailable: r.classList.contains("is-unavailable"),
      reason: (r.querySelector(".cp-shortcut-reason")?.textContent || "").trim().slice(0, 80)
    })));
  })()`);
  return JSON.parse(raw);
}

/**
 * The seven windows the shipped View > Windows flyout always lists
 * (WINDOW_SWITCHER in workspace-desktop-shell.ts:937-945). They are opened through the
 * flyout's own rows, which is the path a user takes and the path that reaches the
 * shell's canonical onWindowOpen handler.
 */
const CANONICAL_WINDOWS = ["schedule", "project", "wbs", "resources", "assignments", "reports", "tracking"];

/**
 * Harness fix (deterministic catalogue): getDesktopShortcuts() appends one Alt+N row
 * per *open* window, so a catalogue taken straight after boot lists two window rows
 * and one taken after the chord sweep lists nine. The stage31/stage32 dumps differed
 * by exactly those seven rows, which is leftover state, not product behaviour, and it
 * made every CATALOGUE_STATUS_MISMATCH comparison depend on what ran before it. The
 * canonical window set is therefore opened inside the phase, so the full Alt+1..7
 * mapping is measured in every run.
 */
async function openCanonicalWindows() {
  const out = [];
  for (const key of CANONICAL_WINDOWS) {
    const result = await page.evaluate(`(() => {
      const tab = document.querySelector('[data-window-tab="${key}"]');
      if (tab) return "already-open";
      const menu = document.querySelector('[data-desktop-menu="view"]');
      if (!menu) return "no-view-menu";
      menu.click();
      const trigger = document.querySelector('[data-desktop-submenu-trigger="view.windows"]');
      if (!trigger) return "no-windows-submenu";
      trigger.click();
      const popup = document.querySelector('[data-desktop-submenu-popup="view.windows"]');
      if (!popup || popup.hidden) return "submenu-not-open";
      const row = popup.querySelector('[data-desktop-window="${key}"]');
      if (!row) return "no-window-row";
      if (row.hasAttribute("disabled")) return "disabled:" + (row.querySelector(".cp-menubar-item-reason")?.textContent || "").trim();
      row.click();
      return "view-windows-row";
    })()`);
    await sleep(550);
    const opened = await page.evaluate(`Boolean(document.querySelector('[data-window-tab="${key}"]'))`);
    out.push({ window: key, via: String(result), opened });
  }
  // The activity grid must be the active surface for the selection precondition below.
  await ensureActiveWindow("schedule");
  const order = await page.evaluate(`JSON.stringify([...document.querySelectorAll("[data-window-tab]")].map((t) => t.dataset.windowTab))`);
  return { opened: out, tab_order: JSON.parse(order) };
}

/**
 * Harness fix (CATALOGUE_STATUS_MISMATCH): the earlier catalogue dump was taken
 * while no activity was selected, then compared against chord probes that did
 * select one. The two states were never measured alike, so a consistent product
 * could not be told apart from a stale catalogue. This phase reads the shortcuts
 * catalogue with the same precondition the chord probes use.
 */
async function runCataloguePhase() {
  await resetToBaseline();
  // Harness fix: the phase pins its own locale as well as its own window set. The
  // first standalone catalogue run inherited Persian from boot and produced different
  // reason text from the English sweep, so the dump was not comparable across runs.
  const localePinned = await setWorkspaceLocale("en");
  const windows = await openCanonicalWindows();
  const selection = await ensureRowSelection();
  /* Harness fix (CATALOGUE_STATUS_MISMATCH on the clipboard rows): the catalogue marks
     Ctrl+V and Del unavailable while the activity clipboard is empty (main.ts derives
     caps.hasClipboard from hasActivityClipboard). The chord probes copy first, so the
     catalogue has to be read in the same state or a consistent product looks like a
     mismatch. The copy runs through the app's own Ctrl+C handler, not a stub. */
  let clipboardSetup = null;
  if (selection.selected && !process.env.NO_SELECT) {
    await focusShell();
    await pressCombo(normalizeCombo("Ctrl+C"));
    await sleep(600);
    const afterCopy = await snap();
    clipboardSetup = { via: "Ctrl+C", notice: afterCopy.opNotice ?? null, selected_rows: afterCopy.selectedRows };
  }
  const opened = await openShortcutsDialog();
  const rows = opened.open ? await dialogRows() : [];
  const gridSelectionWhileOpen = (await snap()).selectedRows;
  await closeEverything();
  const out = {
    at: new Date().toISOString(),
    precondition: {
      locale: localePinned,
      clicked: selection.clicked,
      selected: selection.selected,
      selectedId: selection.selectedId,
      window_precondition: windows,
      clipboard: clipboardSetup,
    },
    grid_selection_while_dialog_open: gridSelectionWhileOpen,
    dialog_open: opened.open,
    dialog_via: opened.via,
    rows: rows.map((r) => ({ id: r.id, keys: r.keys, unavailable: r.unavailable, reason: r.reason })),
  };
  store("catalogue-selected.json", out);
  log(`  catalogue with selection: ${out.rows.length} rows (window rows ${out.rows.filter((r) => r.id.startsWith("shortcut.window.")).length}, tabs ${windows.tab_order.length}), unavailable ${out.rows.filter((r) => r.unavailable).length}, selection while open=${gridSelectionWhileOpen}, clipboard=${clipboardSetup ? "copied" : "empty"}`);
  for (const r of out.rows.filter((r) => r.unavailable)) log(`    unavailable: ${r.id} ${r.keys} - ${r.reason}`);
  for (const w of windows.opened) if (!w.opened) log(`    window not opened: ${w.window} via ${w.via}`);
  return out;
}

/* ------------------------------------------------------- Phase: context menus (ENG-CTX) */

/**
 * Every right-click surface the Engineering workspace owns. `window` is the surface's
 * owning window (activated through the shell's own Window flyout row), `selector` the
 * element the pointer lands on, and `expected` the context kind the app should resolve
 * from it (workspace-view.ts:2023 for the schedule surfaces, the register bindings in
 * workspace-expenses/reports/risks/thresholds for the registers). The probe records the
 * kind the menu actually rendered, so a surface that resolves to the wrong menu is a
 * finding rather than an assumption.
 */
const CTX_SURFACES = [
  { id: "table-activity", window: "schedule", selector: "#cp-activity-grid tbody tr[data-activity-id]", expected: "table-activity" },
  { id: "table-header", window: "schedule", selector: "#cp-activity-grid thead th[data-column-id]", expected: "table-header" },
  { id: "table-wbs", window: "schedule", selector: "#cp-activity-grid tr[data-wbs-row]", expected: "table-wbs" },
  { id: "gantt-activity", window: "schedule", selector: "#cp-gantt [data-gantt-activity-id]", expected: "gantt-activity", gantt: true },
  { id: "gantt-wbs", window: "schedule", selector: "#cp-gantt .cp-gantt-group-row[data-gantt-wbs-id]", expected: "gantt-wbs", gantt: true },
  { id: "gantt-link", window: "schedule", selector: "[data-gantt-link-hit],[data-gantt-link]", expected: "gantt-link", gantt: true },
  { id: "gantt-timescale", window: "schedule", selector: "#cp-gantt .cp-gantt-axis", expected: "gantt-timescale" },
  { id: "gantt-chart", window: "schedule", selector: "#cp-gantt", expected: "gantt-empty" },
  /* Harness fix: expected kind taken from the app's own kind string (workspace-view.ts
     CONTEXT_MENU_LABELS), not a guess - the earlier "details" expectation reported a
     mismatch against a menu that was rendering correctly. */
  { id: "activity-details", window: "schedule", selector: "#cp-details", expected: "activity-details" },
  { id: "toolbar-rail", window: "schedule", selector: "[data-tool-rail] [data-tool-rail-button]", expected: "button" },
  /**
   * The first rail button is a navigation command, and navigation commands belong to one
   * family, so every "Move to toolbar" row on it is legitimately disabled and the enabled
   * branch never runs. prefs.user (User Preferences) is registered in layout, administrator
   * and administration (workspace-toolbar-registry.ts:267), so this surface exercises the
   * move-to-family path Help documents on p.24.
   */
  { id: "toolbar-rail-multi", window: "schedule", selector: '[data-tool-rail-button][data-tool-command-id="prefs.user"]', expected: "button" },
  { id: "toolbar-family", window: "schedule", selector: "[data-tool-rail] [data-tool-family]", expected: "family" },
  { id: "toolbar-dock", window: "schedule", selector: "[data-toolbar-dock], [data-tool-rail]", expected: "rail" },
  { id: "risk-register", window: "risks", selector: "[data-risk-row]", expected: "risk", register: "[data-risk-action=\"new\"]" },
  { id: "threshold-register", window: "thresholds", selector: "[data-threshold-row]", expected: "threshold", register: "[data-threshold-action=\"new\"]" },
  { id: "report-register", window: "reports", selector: "[data-report-row]", expected: "report", register: "[data-report-action=\"new\"]" },
  { id: "expense-register", window: "expenses", selector: "[data-expense-row]", expected: "expense", register: "[data-expense-action=\"new\"]" },
  { id: "cost-account-register", window: "expenses", selector: "[data-cost-account-row]", expected: "cost-account", register: "[data-cost-account-action=\"new\"]" },
];

/**
 * Commands the phase is allowed to actually run. Delete, Dissolve, Paste and the
 * relationship removals are excluded: the audit must not destroy or insert seeded
 * project rows, and §9 forbids unapproved data changes even against the temporary
 * SQLite preview runtime this instrument owns. Their enabled state, icon, reason and
 * command id are still measured in full - only the execution is withheld, and the
 * matrix records that as a scope limit rather than a product result. Everything else
 * is reversible or opens a surface.
 */
const CTX_SAFE_COMMANDS = new Set([
  "details", "add", "link", "columns", "line-numbers", "font-row", "group-sort", "filters",
  "edit.export-excel", "activity.assign-resources", "edit.copy", "edit.cut",
  "expand-all", "collapse-all", "collapse-to", "expand-wbs", "collapse-wbs", "wbs-details",
  "group-wbs", "bars", "relationships", "layout-options", "user-preferences",
  "reset-table-split", "reset-details-split", "reset-column-widths",
  "sort-asc", "sort-desc", "hide-column", "scale-day", "scale-week", "scale-month",
  "scale-quarter", "scale-year", "relationship-edit", "relationship-predecessor",
  "relationship-successor", "edit", "run", "view", "open", "show", "duplicate", "properties",
  "customize-details", "toggle-family", "move-family", "dock-family", "open-add-remove",
  "reset-rename", "toggle-lock", "open-customize", "move-button", "move-to-family",
  "hide-button", "style-family", "toggle-separator", "reset-family", "rename-apply",
  /* Edit ▸ Assign on an activity row (Help Ch.2 printed p.48-49). The parent row only
     opens its flyout; every child routes to an existing desktop command that activates a
     window or opens a create form - none of them submits anything - so all six are safe to
     execute, which §1 requires rather than leaving them inventoried-only. */
  "edit.assign", "edit.assign.resources", "edit.assign.roles", "edit.assign.activity-codes",
  "edit.assign.predecessors", "edit.assign.successors",
]);

/**
 * Toolbar actions that rewrite the whole toolbar model (reset every family, create or
 * delete a custom toolbar). Help documents them, so §1 forbids dropping the row. The
 * toolbar model is a browser preference only (main.ts:3658 "never touch the saved
 * Activity Layout or project records"), and restoreToolbarPrefs() puts it back after the
 * row runs, so on a toolbar surface these are executed like any other command; on a
 * surface whose preferences the phase cannot snapshot they stay inventoried-only and are
 * cross-referenced to apps/web/e2e/toolbar-rails-v26.mjs.
 */
const CTX_CONFIG_ONLY = new Set(["reset-all", "create-custom", "delete-custom"]);

/**
 * Harness fix (the Reset rows had nothing to reset): every executed toolbar row is
 * followed by restoreToolbarPrefs(), which is what makes the sweep safe, but it also
 * means a Reset row was measured from the default configuration it is supposed to
 * restore - so the click changed nothing and the row looked inert. These rows now get
 * their documented precondition inside their own measurement window: the rail is dirtied
 * first through another row of the same menu (Hide Button, a family's visibility row, or
 * the rename form), and only then is the Reset row executed. No product behaviour is
 * invented; the commands are the app's own menu rows.
 */
const CTX_NEEDS_DIRTY = new Set(["reset", "reset-family", "reset-all", "reset-rename"]);

/**
 * Commands whose second execution returns the workspace to the state before the first
 * (they are toggles or move-by-one controls). The phase runs them, records the effect,
 * then runs them again so the next surface starts from the measured baseline - without
 * this, executing "Show Bars" left the chart without bars and every later Gantt surface
 * read as a missing menu.
 */
const CTX_REVERSIBLE = new Set(["bars", "toggle-family", "toggle-lock", "line-numbers", "relationships"]);

/**
 * Reads the portal menu the engine appends to document.body.
 * Harness fix (NO MENU on the toolbar surfaces): the toolbar rail owns a second menu
 * implementation ([data-tool-menu] in workspace-toolbar-view.ts:505) that the shared
 * portal never sees, so a right-click that the app answered with a full toolbar menu
 * was recorded as "no menu". Both containers are now read, and the source is reported.
 */
async function contextMenuDump() {
  const raw = await page.evaluate(`(() => {
    const tool = document.querySelector("[data-tool-menu]");
    if (tool) return JSON.stringify({
      open: true,
      engine: "toolbar",
      kind: tool.dataset.toolMenu ?? "",
      label: tool.getAttribute("aria-label") ?? "",
      dir: tool.getAttribute("dir") ?? "",
      inBody: tool.parentElement === document.body,
      x: -1,
      y: -1,
      left: Math.round(tool.getBoundingClientRect().left),
      top: Math.round(tool.getBoundingClientRect().top),
      items: [...tool.querySelectorAll("[data-tool-menu-action],[data-tool-focus-key=\\"rename-apply\\"]")].map((b) => ({
        command: b.dataset.toolMenuAction ?? "rename-apply",
        /**
         * Harness fix (duplicate action ids): one toolbar menu reuses a single
         * data-tool-menu-action across several distinct rows ("Button style" ships
         * style-family three times, "Move to toolbar" ships move-to-family once per
         * toolbar), so clicking the first match re-tested the same row and reported
         * the checked default as an inert command. data-tool-focus-key identifies the
         * row, so every menu row is now inventoried and executed individually.
         */
        focusKey: b.dataset.toolFocusKey ?? "",
        label: (b.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 60),
        shortcut: "",
        disabled: b.hasAttribute("disabled") || b.getAttribute("aria-disabled") === "true",
        checked: b.getAttribute("aria-checked") === "true",
        reason: (b.getAttribute("title") || "").trim().slice(0, 90),
        hasIcon: Boolean(b.querySelector("svg,path")),
        family: b.dataset.toolFamily ?? null,
        focused: document.activeElement === b,
      })),
    });
    const menus = [...document.querySelectorAll("[data-activity-context-menu]")];
    if (!menus.length) return JSON.stringify({ open: false });
    const menu = menus[0];
    return JSON.stringify({
      open: true,
      engine: "portal",
      kind: menu.dataset.contextMenuKind ?? "",
      label: menu.getAttribute("aria-label") ?? "",
      dir: menu.getAttribute("dir") ?? "",
      inBody: menu.parentElement === document.body,
      x: Number(menu.dataset.contextMenuX ?? -1),
      y: Number(menu.dataset.contextMenuY ?? -1),
      left: Math.round(menu.getBoundingClientRect().left),
      top: Math.round(menu.getBoundingClientRect().top),
      /**
       * Every surface of the open menu is inventoried: a flyout parent row and the
       * child rows it carries are separate menu commands in Help (Edit ▸ Assign on an
       * activity, printed p.48-49), and the audit matrix has one row per command.
       */
      items: menus.flatMap((surface) => [...surface.querySelectorAll("[data-activity-menu-command]")].map((b) => ({
        command: b.dataset.activityMenuCommand ?? "",
        depth: surface.dataset.contextMenuDepth ?? "0",
        /** The parent row a flyout belongs to, read from the surface itself. */
        parent: surface.dataset.contextSubmenuFor ?? "",
        submenu: surface.dataset.contextMenuDepth !== "0",
        flyoutParent: b.hasAttribute("data-context-parent"),
        hidden: surface.hidden === true,
        label: (b.querySelector(".cp-context-text")?.textContent || "").trim().slice(0, 60),
        shortcut: (b.querySelector(".cp-context-shortcut")?.textContent || "").trim(),
        disabled: b.hasAttribute("disabled") || b.getAttribute("aria-disabled") === "true",
        checked: b.getAttribute("aria-checked") === "true",
        reason: (b.getAttribute("title") || "").trim().slice(0, 90),
        hasIcon: Boolean(b.querySelector(".cp-context-icon svg,.cp-context-icon path")),
        focused: document.activeElement === b,
      }))),
    });
  })()`);
  return JSON.parse(raw);
}

/** Right-clicks a surface through the app's own contextmenu listener. */
async function rightClick(selector) {
  return JSON.parse(await page.evaluate(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return JSON.stringify({ found: false });
    const rect = el.getBoundingClientRect();
    if (!rect.width || !rect.height) return JSON.stringify({ found: true, visible: false });
    const event = new MouseEvent("contextmenu", {
      bubbles: true, cancelable: true, view: window,
      clientX: Math.round(rect.left + Math.min(rect.width / 2, 40)),
      clientY: Math.round(rect.top + Math.min(rect.height / 2, 12)),
    });
    el.dispatchEvent(event);
    return JSON.stringify({ found: true, visible: true, default_prevented: event.defaultPrevented, x: Math.round(event.clientX), y: Math.round(event.clientY) });
  })()`));
}

/** True while either menu engine has a surface in the document. */
async function menuIsOpen() {
  return await page.evaluate(`Boolean(document.querySelector("[data-tool-menu],[data-activity-context-menu]"))`);
}

async function clickContextCommand(command, focusKey = "") {
  return page.evaluate(`(() => {
    const safe = ${JSON.stringify(String(command).replace(/["\\]/g, "\\$&"))};
    const focus = ${JSON.stringify(String(focusKey).replace(/["\\]/g, "\\$&"))};
    const tool = document.querySelector("[data-tool-menu]");
    if (tool) {
      const selector = '[data-tool-menu-action="' + safe + '"]' + (focus ? '[data-tool-focus-key="' + focus + '"]' : "");
      const action = tool.querySelector(selector)
        /* Harness fix (the rename Apply row read "no-row"): the Apply control is a form
           submit, so it carries only data-tool-focus-key (workspace-toolbar-view.ts:426)
           and no data-tool-menu-action. The focus key is the product's own identifier for
           the row, so it is a legitimate way to reach it. */
        ?? (focus ? tool.querySelector('[data-tool-focus-key="' + focus + '"]') : null);
      if (!action) return "no-row";
      if (focus && action.dataset.toolMenuAction && action.dataset.toolMenuAction !== safe) return "no-row";
      if (action.hasAttribute("disabled") || action.getAttribute("aria-disabled") === "true") return "disabled";
      action.click();
      return "clicked";
    }
    const menus = [...document.querySelectorAll("[data-activity-context-menu]")];
    if (!menus.length) return "no-menu";
    /* A flyout is a second body-level surface, so a child command lives outside the
       root menu. Search every surface, and only a rendered one: clicking a row inside
       a hidden flyout would run the command without the user being able to reach it. */
    for (const menu of menus) {
      if (menu.hidden === true) continue;
      const row = menu.querySelector('[data-activity-menu-command="' + safe + '"]');
      if (!row) continue;
      if (row.hasAttribute("disabled")) return "disabled";
      row.click();
      return "clicked";
    }
    return "no-row";
  })()`);
}

/**
 * Portal-menu surface state. Flyouts are created hidden and only shown by their
 * parent row, so a rise in the visible-flyout count is direct evidence that the
 * parent row did what Help documents (Ch.2 printed p.48-49: Edit ▸ Assign).
 */
async function portalMenuState() {
  return JSON.parse(await page.evaluate(`JSON.stringify((() => {
    const menus = [...document.querySelectorAll("[data-activity-context-menu]")];
    return {
      surfaces: menus.length,
      flyouts: menus.filter((m) => m.dataset.contextMenuDepth !== "0").length,
      visibleFlyouts: menus.filter((m) => m.dataset.contextMenuDepth !== "0" && m.hidden !== true).length,
      focused: (document.activeElement && document.activeElement.dataset) ? document.activeElement.dataset.activityMenuCommand ?? "" : "",
    };
  })())`));
}

/** Opens a collapsed WBS tree using the shell's own View > Expand All row. */
async function expandWbsTree() {
  const viaButton = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("[data-tool-rail-button]")].find((b) => /expand-all/.test(b.dataset.toolCommandId ?? ""));
    if (!button) return "no-toolbar-button";
    if (button.hasAttribute("disabled")) return "disabled";
    button.click();
    return "clicked";
  })()`);
  if (viaButton === "clicked") return `toolbar-button`;
  const viaMenu = await page.evaluate(`(() => {
    const menu = document.querySelector('[data-desktop-menu="view"]');
    if (!menu) return "no-view-menu";
    menu.click();
    const row = document.querySelector('[data-desktop-command="view.expand-all"]');
    if (!row) return "no-menu-row";
    if (row.hasAttribute("disabled") || row.getAttribute("aria-disabled") === "true") {
      return "disabled:" + (row.querySelector(".cp-menubar-item-reason")?.textContent ?? "").trim();
    }
    row.click();
    return "clicked";
  })()`);
  await sleep(1200);
  await closeEverything();
  return `${viaButton}/${viaMenu}`;
}

async function runChordSetup(kind, before) {
  if (kind !== "hide-column") return { setup_status: `unknown:${kind}`, applied: false };
  apiWrites = [];
  await resetToBaseline();
  const activation = await ensureActiveWindow("schedule");
  await sleep(400);
  const header = await rightClick("#cp-activity-grid thead th[data-column-id]");
  if (!header.found || !header.visible) {
    return { setup_status: "header-unreachable", window_activation: activation, applied: false };
  }
  await sleep(300);
  const dump = await contextMenuDump();
  const row = (dump.items ?? []).find((item) => item.command === "hide-column");
  if (!dump.open || !row) {
    await press("Escape", "Escape", 27, 0, 200);
    return { setup_status: "no-hide-column-row", menu_kind: dump.kind ?? null, window_activation: activation, applied: false };
  }
  if (row.disabled) {
    await press("Escape", "Escape", 27, 0, 200);
    return { setup_status: `hide-column-disabled:${row.reason}`, window_activation: activation, applied: false };
  }
  const clicked = await clickContextCommand("hide-column");
  await sleep(1600);
  const after = await snap();
  const result = {
    setup_status: `${clicked}:columns:${before.columnCount}->${after.columnCount}`,
    applied: (after.columnCount ?? 0) < (before.columnCount ?? 0),
    columns_before: before.columnCount ?? null,
    columns_after: after.columnCount ?? null,
    window_activation: activation,
    setup_api_writes: [...apiWrites],
  };
  await closeEverything();
  await sleep(250);
  return result;
}

/**
 * Best-effort return to the measured baseline. A chord that fails its test must not
 * leave the audited project's persisted layout dirty for the rows that follow, so the
 * setup is undone through the app's own Columns dialog (View > Fields), the same route
 * a planner uses to re-show a column.
 */
async function restoreHiddenColumns() {
  await resetToBaseline();
  await ensureActiveWindow("schedule");
  await sleep(350);
  const opened = await rightClick("#cp-activity-grid tbody tr[data-activity-id]");
  if (!opened.found) return "grid-unreachable";
  await sleep(300);
  const clicked = await clickContextCommand("columns");
  if (clicked !== "clicked") return `columns-row:${clicked}`;
  await sleep(900);
  const shown = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll("[data-p6-field-visibility][data-p6-field-visible=\\"true\\"]")];
    buttons.slice(0, 3).forEach((b) => b.click());
    return buttons.length;
  })()`);
  await sleep(1400);
  await closeEverything();
  const after = await snap();
  return `restored:${shown}->columns:${after.columnCount}`;
}

async function ensureGanttBars() {
  const count = async () => Number(await page.evaluate(`document.querySelectorAll("#cp-gantt [data-gantt-activity-id]").length`));
  const steps = [];
  let bars = await count();
  if (!bars) {
    // Harness fix (NO MENU on the chart surfaces): the preceding surfaces collapse the
    // WBS tree, so there is no activity row left to right-click and no bar in the chart.
    // The tree is reopened through the shell's own View > Expand All row, which dispatches
    // view.expand-all exactly like the toolbar button and the context-menu command do
    // (main.ts:2865) - no parallel implementation, and it works when the grid is empty.
    steps.push(`expand-all:${await expandWbsTree()}`);
    await sleep(1200);
    bars = await count();
  }
  if (!bars) {
    const opened = await rightClick("#cp-gantt");
    if (opened.found) {
      await sleep(300);
      steps.push(`bars:${await clickContextCommand("bars")}`);
      await sleep(1300);
      bars = await count();
    } else steps.push("bars:chart-target-gone");
  }
  const links = Number(await page.evaluate(`document.querySelectorAll("[data-gantt-link],[data-gantt-link-hit]").length`));
  if (!links) {
    const opened = await rightClick("#cp-gantt");
    if (opened.found) {
      await sleep(300);
      steps.push(`relationships:${await clickContextCommand("relationships")}`);
      await sleep(1200);
    }
  }
  const linksAfter = Number(await page.evaluate(`document.querySelectorAll("[data-gantt-link],[data-gantt-link-hit]").length`));
  await closeEverything();
  await sleep(250);
  return { bars, links: linksAfter, steps };
}

/** Records why a register surface could not be right-clicked (no rows vs window closed). */
async function registerSurfaceState(surface) {
  const raw = await page.evaluate(`(() => JSON.stringify({
    rows: document.querySelectorAll(${JSON.stringify(surface.selector)}).length,
    create_button: Boolean(document.querySelector(${JSON.stringify(surface.register || "none")})),
    active_window: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    open_windows: [...document.querySelectorAll("[data-window-tab]")].map((t) => t.dataset.windowTab),
    notice: (document.querySelector(".cp-calendar-empty, .cp-register-toolbar")?.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 90),
  }))()`);
  return JSON.parse(raw);
}

/**
 * Dirties the toolbar configuration inside the measured row's own before/after window so
 * a Reset row has something to restore (see CTX_NEEDS_DIRTY). Every step goes through a
 * row of the menu that is already open, which is how a user reaches it.
 */
async function dirtyToolbarForReset(surface, target) {
  const pre = await snap();
  let step = "";
  if (target === "reset-rename") {
    const typed = await page.evaluate(`(() => {
      const input = document.querySelector("[data-tool-rename-input]");
      if (!input) return false;
      input.value = "Audit Dirty Label";
      input.dispatchEvent(new Event("input", { bubbles: true }));
      return true;
    })()`);
    step = `renamed:${typed ? await clickContextCommand("rename-apply", "rename-apply") : "no-rename-input"}`;
  } else if (target === "reset-all") {
    step = `hid-family:${await clickContextCommand("toggle-family", "family:navigation")}`;
  } else if (target === "reset-family") {
    /* Harness fix, part 2 (stage39): hiding a button removes its anchor from the rail, so the menu
       the sweep re-opens belongs to whichever family instance the surface selector finds next
       (administration -> layout for prefs.user) and its Reset row restores a family nothing
       dirtied. Dirty the ANCHOR'S OWN FAMILY in a way that keeps the anchor in the DOM - the style
       row, which resetFamily() also undoes (defaultFamilyState, workspace-toolbar-config.ts:80) -
       so the row pressed afterwards belongs to the family that was changed and the anchor is still
       there to open it. */
    const pair = await page.evaluate(`(() => {
      const tool = document.querySelector("[data-tool-menu]");
      if (!tool) return null;
      const reset = tool.querySelector('[data-tool-menu-action="reset-family"]');
      const fam = reset?.dataset?.toolFamily ?? "";
      if (!fam) return { family: "", clicked: "no-reset-row" };
      const style = tool.querySelector('[data-tool-menu-action="style-family"][data-tool-focus-key="style:text"][data-tool-family="' + fam + '"]');
      if (!style) return { family: fam, clicked: "no-style-row" };
      style.click();
      return { family: fam, clicked: "styled-text" };
    })()`);
    step = pair ? `dirtied-${pair.family}:${pair.clicked}` : "no-reset-family-row";
  } else {
    step = `hid-button:${await clickContextCommand("hide-button", "hide")}`;
  }
  await sleep(900);
  const post = await snap();
  const delta = activationReasons(pre, post, []);
  if (!(await menuIsOpen())) {
    await rightClick(surface.selector);
    await sleep(350);
  }
  return `${step} dirtied=${delta.length ? delta.join(";").slice(0, 100) : "no-visible-change"}`;
}

async function runContextMenuPhase() {
  /* Same resume rule as the sweep phases: a surface already measured in this stage is
     carried forward unless REDO_CTX names it (or "all"). */
  const carried = process.env.REDO_CTX === "all" ? null : loadExisting("context-menus.json");
  const done = new Set((carried?.surfaces ?? []).map((s) => s.surface));
  const redoCtx = new Set((process.env.REDO_CTX || "").split(",").map((v) => v.trim().toLowerCase()).filter(Boolean));
  const surfaces = [];
  for (const surface of CTX_SURFACES) {
    if (carried && done.has(surface.id) && !redoCtx.has(surface.id)) {
      const prior = carried.surfaces.find((s) => s.surface === surface.id);
      surfaces.push(prior);
      log(`  ${surface.id}: carried from this stage (items=${prior.items?.length ?? 0} ran=${(prior.runs ?? []).filter((r) => r.executed).length})`);
      continue;
    }
    await resetToBaseline();
    await setWorkspaceLocale("en");
    const activation = await ensureActiveWindow(surface.window);
    await sleep(400);
    /* Harness fix (NO MENU on the chart surfaces): the preceding surfaces collapse the
       WBS tree and toggle the bars off, so the chart had no bar under the pointer and the
       probe reported a missing menu instead of a working one. The bar is restored through
       the app's own commands before the chart surfaces are measured. */
    const ganttPrep = surface.gantt ? await ensureGanttBars() : null;
    const registerState = surface.register ? await registerSurfaceState(surface) : null;
    const click = await rightClick(surface.selector);
    await sleep(350);
    const dump = click.found ? await contextMenuDump() : { open: false };
    const entry = {
      surface: surface.id,
      window: surface.window,
      expected_kind: surface.expected,
      actual_kind: dump.kind || null,
      menu_engine: dump.engine ?? null,
      window_activation: activation,
      gantt_prep: ganttPrep,
      register_state: registerState,
      target: click,
      menu_open: Boolean(dump.open),
      anchored_in_body: dump.inBody ?? false,
      label: dump.label ?? "",
      dir: dump.dir ?? "",
      /** The engine positions in viewport coordinates; a menu at 0,0 is misplaced. */
      position: dump.open ? { x: dump.x, y: dump.y, left: dump.left, top: dump.top, at_pointer: Math.abs(dump.left - (click.x ?? -1)) < 40 } : null,
      items: dump.items ?? [],
      runs: [],
    };
    if (dump.open) await press("Escape", "Escape", 27, 0, 200);
    /* Toolbar rows persist a browser preference, so the preference is captured once per
       surface and put back after every executed row (see snapshotToolbarPrefs). */
    const toolbarScoped = /^toolbar-/.test(surface.id);
    const prefsBaseline = toolbarScoped ? await snapshotToolbarPrefs() : null;
    for (const item of entry.items) {
      if (!item.command) continue;
      const focusKey = item.focusKey || "";
      const executable = CTX_SAFE_COMMANDS.has(item.command) || (toolbarScoped && CTX_CONFIG_ONLY.has(item.command));
      if (!executable) {
        // Recorded so the matrix can distinguish "the audit refused to run a destructive
        // command" from "the command does nothing" - they are different dispositions.
        const notTested = item.disabled
          ? `ROW_DISABLED:${item.reason || "no reason text"}`
          : surface.register
            ? `EMPTY_REGISTER_SCOPE: the audit dataset holds no ${surface.id} row, §9 forbids inserting one; the same menu is executed against created fixtures by apps/web/e2e/register-context-menus-v26.mjs`
            : CTX_CONFIG_ONLY.has(item.command)
              ? `CONFIG_WIDE_SCOPE: rewrites the whole toolbar model; executed against the toolbar rail by apps/web/e2e/toolbar-rails-v26.mjs`
              : "DATA_SAFETY_SCOPE: mutating command, §9 keeps the audit off seeded project data";
        entry.runs.push({
          command: item.command,
          focus_key: focusKey || null,
          via: item.disabled ? "disabled-row" : "withheld",
          executed: false,
          activation: [],
          not_tested_reason: notTested,
        });
        continue;
      }
      if (item.disabled) {
        entry.runs.push({ command: item.command, focus_key: focusKey || null, via: "disabled-row", executed: false, activation: [], not_tested_reason: `ROW_DISABLED:${item.reason || "no reason text"}` });
        continue;
      }
      await resetToBaseline();
      await ensureActiveWindow(surface.window);
      await sleep(250);
      let again = await rightClick(surface.selector);
      if (!again.found && surface.gantt) {
        // The tree collapsed between the inventory and the execution: restore the bar
        // and retry once, so a working command is not recorded as unreachable.
        await ensureGanttBars();
        again = await rightClick(surface.selector);
      }
      if (!again.found) {
        /* Harness fix (TARGET_GONE for a whole run of rows): "Collapse All" on the WBS band
           hides every activity row, and the next right-click then finds no target, so the
           remaining rows were scored unreachable although the menu works. The tree is put
           back through the app's own View > Expand All row and the right-click retried
           before the row gives up. */
        await expandWbsTree();
        await sleep(400);
        again = await rightClick(surface.selector);
        entry.tree_restores = (entry.tree_restores ?? 0) + 1;
      }
      if (!again.found) { entry.runs.push({ command: item.command, focus_key: focusKey || null, via: "target-gone", executed: false, not_tested_reason: "TARGET_GONE: surface unreachable after baseline reset" }); continue; }
      /* Harness fix (no-row after a reload): the row click above reported the target,
         but the preference restore that follows every toolbar row reloads the page, and
         the first contextmenu of a fresh document is sometimes swallowed by the render
         that is still settling. The menu-open state - not the target - decides whether
         the row can be clicked, so an answer-less right-click is retried once instead of
         scoring a working command as unreachable. */
      if (!(await menuIsOpen())) {
        await closeEverything();
        await sleep(400);
        again = await rightClick(surface.selector);
        await sleep(300);
        entry.reopen_retries = (entry.reopen_retries ?? 0) + 1;
      }
      await sleep(300);
      let submenuStep = null;
      if (item.submenu && item.parent) {
        /* The child row of a flyout is only reachable once its parent is open, which is
           how the desktop menu behaves. Open it through the real parent row and require
           the flyout to become visible before measuring the child. */
        const openParent = await clickContextCommand(item.parent);
        await sleep(500);
        const opened = await portalMenuState();
        submenuStep = `${openParent}:visible-flyouts:${opened.visibleFlyouts}`;
        if (opened.visibleFlyouts === 0) {
          entry.runs.push({ command: item.command, focus_key: focusKey || null, via: "flyout-parent", executed: false, submenu_step: submenuStep, not_tested_reason: `FLYOUT_NOT_OPENED:${item.parent}` });
          await closeEverything();
          continue;
        }
      }
      let dirtyPrecondition = null;
      if (toolbarScoped && CTX_NEEDS_DIRTY.has(item.command)) {
        dirtyPrecondition = await dirtyToolbarForReset(surface, item.command);
      }
      const before = await snap();
      const portalBefore = await portalMenuState();
      const apiWritesBefore = apiWrites.length;
      let precondition = null;
      if (item.command === "rename-apply") {
        /* Help p.24 "Typical Buttons" renames a button through its right-click menu. The
           Apply row submits the form, so the field has to hold a new label first; without
           it the submit writes the label back unchanged and the row would read as inert. */
        const typed = await page.evaluate(`(() => {
          const input = document.querySelector("[data-tool-rename-input]");
          if (!input) return false;
          input.value = "Audit Renamed Button";
          input.dispatchEvent(new Event("input", { bubbles: true }));
          return true;
        })()`);
        precondition = typed ? "typed a new label into [data-tool-rename-input]" : "rename input missing";
      }
      const clicked = await clickContextCommand(item.command, focusKey);
      await sleep(1400);
      const after = await snap();
      const portalAfter = await portalMenuState();
      const reasons = activationReasons(before, after, nativeDialogs.slice());
      /* Harness fix for the shared portal engine: a flyout parent row has no command to
         run - opening the child menu is its entire documented behaviour - so without this
         channel the Assign rows added for Help Ch.2 p.48-49 would score as inert. Only a
         parent row can claim it, and only when a flyout that was closed is now open. */
      if (item.flyoutParent && portalAfter.visibleFlyouts > portalBefore.visibleFlyouts) {
        reasons.push(`submenu-open:${item.command}(${portalBefore.visibleFlyouts}->${portalAfter.visibleFlyouts})`);
      }
      if (apiWrites.length > apiWritesBefore) reasons.push("api-write");
      const railLabel = await page.evaluate(`(() => {
        // Same icon-rail rule as the captions channel: workspace-toolbar-view.ts:104 only
        // emits the text span when the family style is not "icon", so a renamed button in an
        // icon rail is findable through aria-label and not through textContent.
        const b = [...document.querySelectorAll("[data-tool-rail-button]")].find((x) => ((x.textContent || "") + "|" + (x.getAttribute("aria-label") || "")).includes("Audit Renamed Button"));
        return b ? "Audit Renamed Button" : null;
      })()`);
      if (railLabel) reasons.push(`rail-caption-accepted:${railLabel}`);
      let reverted = null;
      if (CTX_REVERSIBLE.has(item.command) && reasons.length) {
        // Put the toggle back so the next surface (and the next stage run) measures the
        // same workspace the inventory was taken from.
        await closeEverything();
        await sleep(250);
        const reopen = await rightClick(surface.selector);
        reverted = reopen.found ? await clickContextCommand(item.command, focusKey) : "target-gone";
        await sleep(900);
      }
      let prefsRestored = null;
      if (toolbarScoped && prefsBaseline) {
        await restoreToolbarPrefs(prefsBaseline);
        prefsRestored = true;
      }
      entry.runs.push({
        command: item.command,
        focus_key: focusKey || null,
        via: clicked,
        precondition,
        dirty_precondition: dirtyPrecondition,
        submenu_step: submenuStep,
        portal_before: portalBefore,
        portal_after: portalAfter,
        executed: reasons.length > 0,
        activation: reasons,
        reverted,
        prefs_restored: prefsRestored,
        rail_label: item.command === "rename-apply" ? railLabel : null,
        notice: after.opNotice ?? null,
        dialogs: after.dialogs,
        active_window: after.activeWindow,
      });
      await closeEverything();
      if (item.command === "collapse-all" || item.command === "collapse-to") {
        // Same reason as the retry above: a collapsed tree leaves no row to right-click on.
        await expandWbsTree();
        await sleep(300);
      }
      await sleep(200);
    }
    surfaces.push(entry);
    /* Store after every surface: the phase is the longest in the suite, and a run that
       is cut short must still leave the surfaces it measured behind. */
    store("context-menus.json", { at: new Date().toISOString(), surfaces });
    log(`  ${surface.id}: ${entry.menu_open ? `menu kind=${entry.actual_kind} items=${entry.items.length} disabled=${entry.items.filter((i) => i.disabled).length}` : "NO MENU"} ran=${entry.runs.filter((r) => r.executed).length}/${entry.runs.length}`);
  }
  /* Harness fix: the per-surface store lives in the measured branch, so a run whose tail is
     entirely carried (REDO_CTX naming only some surfaces) pushed those carried entries into
     `surfaces` but never wrote them - stage35 lost the five register surfaces this way while
     the log showed them as carried. A final store after the loop makes the file match what the
     in-memory result returns, whatever the REDO_CTX selection was. */
  store("context-menus.json", { at: new Date().toISOString(), surfaces });
  await closeEverything();
  return surfaces;
}

async function runResetFamilyPhase() {
  /* Why this phase exists: the sweep says Toolbar (second button) > Reset Toolbar leaves the rail
     unchanged after the same menu hid a button of that family (stage36 and stage37 agree, and the
     dirty step is paired to the family of the row that is pressed). Either the row is inert, or the
     hidden state lives somewhere resetFamily does not touch. This phase walks the real UI and records
     every step's rail and the persisted preference, so the answer comes from the runtime and not from
     a reading of workspace-toolbar-config.ts:472. */
  const readPrefs = () => page.evaluate(`(() => {
    const out = {};
    for (const key of Object.keys(localStorage)) {
      if (!/toolbar|rail|tool/i.test(key)) continue;
      const raw = localStorage.getItem(key) ?? "";
      let parsed = null;
      try { parsed = JSON.parse(raw); } catch { parsed = null; }
      const fams = parsed?.families ?? parsed?.config?.families ?? null;
      // Built with concatenation: a nested template literal here closes the outer one and the
      // instrument stops parsing.
      out[key] = Array.isArray(fams)
        ? fams.map((f) => [f.id, "vis=" + (f.visible ? 1 : 0), "btn=" + (f.buttons ?? []).map((b) => b.id + (b.visible === false ? "!" : "")).join("/")].join(":")).join(" | ")
        : raw.slice(0, 300);
    }
    return JSON.stringify(out);
  })()`);
  const railButtons = async () => (await snap())?.layout?.rail?.buttons ?? "";
  const listRows = () => page.evaluate(`(() => {
    const tool = document.querySelector("[data-tool-menu]");
    if (!tool) return "[]";
    return JSON.stringify([...tool.querySelectorAll("[data-tool-menu-action]")].map((r) => ({
      action: r.dataset.toolMenuAction, family: r.dataset.toolFamily ?? null, key: r.dataset.toolFocusKey ?? null,
      disabled: r.hasAttribute("disabled") || r.getAttribute("aria-disabled") === "true",
      label: (r.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 26),
    })));
  })()`);
  /* Inventory of every open menu, not just the first [data-tool-menu]. The stage38 record showed a
     hide row of one family and a reset row of another inside what looked like one menu, which the
     product markup cannot produce (each rail button sits in its own [data-tool-family] block, and
     buttonContent stamps family.id on both rows). So either two menus are in the DOM and the probe
     read rows from different ones, or the rail readout is mislabelled. This dump decides. */
  const menus = () => page.evaluate(`(() => {
    const all = [...document.querySelectorAll("[data-tool-menu]")];
    return JSON.stringify({
      count: all.length,
      anchor: (() => { const b = document.querySelector('[data-tool-rail-button][data-tool-command-id=\\"prefs.user\\"]'); return b ? b.dataset.toolFamilyId + ":" + b.dataset.toolCommandId : null; })(),
      anchors: [...document.querySelectorAll('[data-tool-rail-button][data-tool-command-id=\\"prefs.user\\"]')].map((b) => b.dataset.toolFamilyId),
      menus: all.map((m) => ({
        kind: m.dataset.toolMenuKind ?? m.dataset.toolMenu ?? null,
        rows: [...m.querySelectorAll("[data-tool-menu-action]")].map((r) => r.dataset.toolMenuAction + "/" + (r.dataset.toolFamily ?? "-") + "/" + (r.dataset.toolFocusKey ?? "-")).slice(0, 40),
      })),
    });
  })()`);
  const results = [];
  for (const surface of CTX_SURFACES.filter((s) => s.id === "toolbar-rail-multi" || s.id === "toolbar-rail")) {
    await resetToBaseline();
    await setWorkspaceLocale("en");
    await ensureActiveWindow(surface.window);
    const entry = { surface: surface.id, selector: surface.selector, steps: [] };
    const step = async (name, fn) => {
      const before = await railButtons();
      const value = await fn();
      await sleep(1000);
      const after = await railButtons();
      entry.steps.push({ name, clicked: value, buttons_before: before.split(",").length, buttons_after: after.split(",").length, delta: shortDelta(before, after), prefs: await readPrefs() });
    };
    await step("open-menu", async () => (await rightClick(surface.selector)).found ?? false);
    entry.menu_rows = JSON.parse(await listRows());
    entry.menus_after_open = JSON.parse(await menus());
    // Click the hide row explicitly and record WHICH row, so the hide and the reset can be compared
    // as the same-menu pair or as two different menus.
    await step("hide-button", () => page.evaluate(`(() => {
      const menus = [...document.querySelectorAll("[data-tool-menu]")];
      for (const m of menus) {
        const row = [...m.querySelectorAll('[data-tool-menu-action="hide-button"]')].find((r) => !r.hasAttribute("disabled") && r.getAttribute("aria-disabled") !== "true");
        if (!row) continue;
        row.click();
        return "clicked:" + (row.dataset.toolFamily ?? "?") + ":" + (row.dataset.toolCommand ?? "?");
      }
      return "no-row";
    })()`));
    await step("reopen-menu", async () => (await rightClick(surface.selector)).found ?? false);
    entry.menus_after_reopen = JSON.parse(await menus());
    /* The reopen above is not the same menu: hiding the button removes it from the rail, so the
       surface selector's first match becomes another family's copy of the command (stage39 showed
       administration -> layout for prefs.user), and that menu's Reset Toolbar correctly resets the
       family it belongs to. The user path that restores a hidden button is the toolbar's own
       Add or Remove Buttons menu, whose Reset row is stamped with the family it restores, so press
       THAT row for the family the hide came from. */
    const hidden = String((entry.steps.find((s) => s.name === "hide-button") || {}).clicked ?? "");
    const hiddenFam = hidden.startsWith("clicked:") ? hidden.slice(8).split(":")[0] : "";
    await step("open-family-menu", () => page.evaluate(`(() => {
      const el = document.querySelector('[data-tool-family="' + ${JSON.stringify(hiddenFam)} + '"] [data-tool-add-remove]');
      if (!el) return "no-add-remove";
      el.click();
      return "opened:" + ${JSON.stringify(hiddenFam)};
    })()`));
    entry.family_menu_rows = JSON.parse(await listRows());
    await step("reset-via-family-menu", () => page.evaluate(`(() => {
      const rows = [...document.querySelectorAll('[data-tool-menu] [data-tool-menu-action="reset-family"]')]
        .filter((r) => (r.dataset.toolFamily ?? "") === ${JSON.stringify(hiddenFam)});
      const target = rows[0];
      if (!target) return "no-row-for-" + ${JSON.stringify(hiddenFam)} + "-of-" + document.querySelectorAll('[data-tool-menu] [data-tool-menu-action="reset-family"]').length;
      if (target.hasAttribute("disabled")) return "disabled";
      target.click();
      return "clicked:" + (target.dataset.toolFamily ?? "?");
    })()`));
    await step("verify-restored", () => page.evaluate(`(() => {
      // "clicked:<family>:<command>" - the command is the third field; reading [1] here asked the
      // rail for a button whose command was literally the family name and reported still-hidden
      // while the same step's rail count had already gone back to 137.
      const parts = ${JSON.stringify(hidden)}.split(":");
      const cmd = parts[2] ?? "";
      const b = [...document.querySelectorAll("[data-tool-rail-button]")]
        .find((x) => x.dataset.toolFamilyId === ${JSON.stringify(hiddenFam)} && x.dataset.toolCommandId === cmd);
      return b ? "present:" + cmd : "still-hidden:" + cmd;
    })()`));
    await step("reset-family", async () => {
      // Press the row whose family is the anchor's family, the same row the sweep measures.
      return page.evaluate(`(() => {
        const tool = document.querySelector("[data-tool-menu]");
        const rows = [...(tool ? tool.querySelectorAll('[data-tool-menu-action="reset-family"]') : [])];
        const target = rows.find((r) => r.dataset.toolFocusKey === "reset") ?? rows[0];
        if (!target) return "no-row";
        if (target.hasAttribute("disabled")) return "disabled";
        target.click();
        return "clicked:" + (target.dataset.toolFamily ?? "?") + " of " + rows.length + " row(s)";
      })()`);
    });
    entry.reset_rows_seen = JSON.parse(await listRows()).filter((r) => r.action === "reset-family");
    await step("reopen-after-reset", async () => (await rightClick(surface.selector)).found ?? false);
    await step("control-reset-all", () => clickContextCommand("reset-all", "reset-all"));
    await restoreToolbarPrefs();
    results.push(entry);
    log(`  reset-family ${surface.id}: ${entry.steps.map((s) => `${s.name}=${s.delta === "reordered" ? "reordered" : (s.delta || "no-delta")}`).join(" -> ")}`);
  }
  store("reset-family.json", { at: new Date().toISOString(), surfaces: results });
}

/* ---------------------------------------------------------------- Stage 3: search */

const QUERIES_ALL = ["save", "ذخیره", "ctrl+s", "Ctrl+S", "f9", "schedule", "زمان", "layout", "چیدمان", "print", "چاپ", "find", "یافتن"];
const CHUNK = Number(process.env.CHUNK || 1);
const QUERIES = QUERIES_ALL.slice((CHUNK - 1) * 7, CHUNK * 7);
const PASS = process.env.PASS || "default";

async function setWorkspaceLocale(locale) {
  const result = await page.evaluate(`(() => {
    const s = document.querySelector("[data-workspace-language]");
    if (!s) return "no-select";
    s.value = ${JSON.stringify(locale)};
    s.dispatchEvent(new Event("change", { bubbles: true }));
    return s.value;
  })()`);
  await sleep(1000);
  return result;
}

async function docFacts() {
  return JSON.parse(await page.evaluate(`(() => JSON.stringify({
    lang: document.documentElement.lang || "(none)",
    dir: document.documentElement.dir || "(none)",
    select_value: document.querySelector("[data-workspace-language]")?.value ?? null,
    storage: Object.keys(localStorage).filter((k) => /lang|locale|shortcut|workspace/i.test(k)).map((k) => k + "=" + String(localStorage.getItem(k)).slice(0, 60))
  }))()`));
}

async function searchPass(locale, tag) {
  const opened = await openShortcutsDialog();
  const results = { locale, tag, dialog_open: opened.open, dialog_via: opened.via, default_rows: null, queries: [] };
  if (!opened.open) {
    results.error = "SHORTCUT_DIALOG_DID_NOT_OPEN";
    store(`search-${tag}.json`, results);
    return results;
  }
  results.default_rows = (await dialogRows()).filter((r) => !r.hidden).map((r) => r.id);
  results.row_count = results.default_rows.length;
  for (const query of QUERIES) {
    let visible = [];
    try {
      await page.setInput(SEARCH_SEL, query);
      await sleep(300);
      const rows = await dialogRows();
      visible = rows.filter((r) => !r.hidden).map((r) => ({ id: r.id, keys: r.keys, label: r.label, unavailable: r.unavailable }));
    } catch (error) {
      results.queries.push({ query, error: String(error?.message ?? error).split(NL)[0] });
      store(`search-${tag}.json`, results);
      continue;
    }
    results.queries.push({ query, visible_count: visible.length, ids: visible.map((v) => v.id), sample: visible.slice(0, 4) });
    log(`  [${tag}] "${query}" -> ${visible.length}: ${visible.map((v) => v.id.replace("shortcut.", "")).join(", ") || "-"}`);
    store(`search-${tag}.json`, results);
  }
  await page.setInput(SEARCH_SEL, "");
  await sleep(250);
  results.restored_rows = (await dialogRows()).filter((r) => !r.hidden).map((r) => r.id);
  await closeEverything();
  results.dialog_closed = !(await page.evaluate(`Boolean(document.querySelector(${JSON.stringify(DIALOG_SEL)}))`));
  store(`search-${tag}.json`, results);
  return results;
}

async function runPass() {
  const tag = `${PASS}-c${CHUNK}`;
  const out = { pass: PASS, chunk: CHUNK, queries_attempted: QUERIES, doc_before: await docFacts(), passes: [] };
  const fresh = { lang: out.doc_before.lang, dir: out.doc_before.dir, select_value: out.doc_before.select_value };
  out.storage_language_keys = out.doc_before.storage.filter((k) => /lang|locale/i.test(k));
  out.select_options = JSON.parse(await page.evaluate(`(() => JSON.stringify([...(document.querySelector("[data-workspace-language]")?.options ?? [])].map((o) => o.value)))()`));

  const doSwitch = PASS.startsWith("en") ? "en" : PASS.startsWith("fa") ? "fa" : null;
  if (doSwitch) {
    out.switch_result = await setWorkspaceLocale(doSwitch);
    out.doc_after_switch = await docFacts();
  }
  if (PASS.endsWith("reload")) {
    await page.navigate(`${baseUrl}/app?view=live&project=${PROJECT}`, "#cp-activity-grid tbody tr[data-activity-id]", "reload");
    await sleep(1400);
    out.doc_after_reload = await docFacts();
    out.reload_kept_locale = out.doc_after_reload?.lang === doSwitch;
  }
  log(`  pass ${tag}: fresh=${fresh.lang} switch=${out.switch_result ?? "-"} now=${(out.doc_after_reload ?? out.doc_after_switch ?? fresh).lang}`);
  out.passes.push(await searchPass((out.doc_after_reload ?? out.doc_after_switch ?? fresh).lang, tag));
  store(`search-${tag}.json`, out);

  const lines = ["pass	locale	query	visible_count	row_ids"];
  for (const p of out.passes) {
    for (const q of p.queries) {
      lines.push([tag, p.locale, q.query, q.error ? "ERROR" : q.visible_count, q.error ? q.error : q.ids.join(",")].join("	"));
    }
  }
  writeFileSync(join(OUT, `search-${tag}.tsv`), `${lines.join("\n")}\n`);
  return out;
}

/* ------------------------------------------------------------------ Stage 2: keys */

/* Harness fix (CATALOGUE_STATUS_MISMATCH on K124): the shell's own catalogue says
   Ctrl+V is unavailable "Copy or cut an activity first; the clipboard is empty",
   while the chord probe pressed it on a cold clipboard and then compared that state
   against a catalogue row taken after a copy. The paste chord is measured from its
   documented precondition instead, and the setup press is recorded so the evidence
   says which key did what. Expectations are not relaxed: the paste chord still has
   to produce its own activation or write. */
const CHORD_PRECONDITIONS = new Map([
  ["K124", { sequence: "Ctrl+C", note: "copied the selected activity first (CUBI catalogue: clipboard must be non-empty)" }],
  /* Harness fix (CHORD_CLAIMED_NO_COMMAND on K121): CUBI's Ctrl+Z runs edit.undo, which
     restores the previous *persisted layout revision* (main.ts:3568). Measured on a cold
     project that holds a single revision the command honestly has nothing to restore, so
     the chord was scored inert from an undocumented starting state. The probe now makes
     one real layout change first - Hide Column from the column header's own context menu,
     the route a planner uses - and measures Ctrl+Z against that state. The setup is
     recorded separately and the chord still has to produce its own columns:* delta. */
  ["K121", { setup: "hide-column", note: "hid a column through the header context menu first, so there is a persisted layout revision to undo" }],
]);

/* Harness fix (the false NO_EFFECT on the Edit chords): Help p.47 documents Cut,
   Copy and Paste against the activity rows of the Activities window, and an earlier
   chord in the same pass can leave another window active (stage31 measured all three
   with "project" active). The window the Help text assumes is therefore restored
   before these rows are measured. */
const CHORD_WINDOW_PRECONDITIONS = new Map([
  ["K122", "schedule"],
  ["K123", "schedule"],
  ["K124", "schedule"],
]);

/** Bring one window to the front through the app's own tab strip. */
async function ensureActiveWindow(menu) {
  const switched = await page.evaluate(`(() => {
    const active = document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null;
    if (active === ${JSON.stringify(menu)}) return null;
    const tab = [...document.querySelectorAll("[data-window-tab]")].find((t) => t.dataset.windowTab === ${JSON.stringify(menu)});
    if (tab) { tab.click(); return "tab"; }
    const row = document.querySelector('[data-desktop-window="${menu}"]');
    if (row) { row.click(); return "menu-row"; }
    return "missing";
  })()`);
  if (switched) await sleep(600);
  return switched;
}

async function probeCombo(combo, context, rowId = null) {
  apiWrites = [];
  nativeDialogs = [];
  /* Harness fix (order of operations): the selection used to be created before
     resetToBaseline(), which reloads the page whenever the workspace drifted and so
     threw the selection away before the measured press. The chord then reached a
     handler with no selected activity and returned without acting, which read as an
     inert command. The documented context is now built after the reset, and that
     context is the baseline the chord is compared against, so the selection itself
     cannot be credited to the key. */
  await resetToBaseline();
  const wantedWindow = rowId ? CHORD_WINDOW_PRECONDITIONS.get(String(rowId).toUpperCase()) : null;
  const windowPrecondition = wantedWindow ? await ensureActiveWindow(wantedWindow) : null;
  // Help documents the Edit chords on a selected activity, so the same
  // precondition the cascade probe uses applies to single chords too.
  const selection = process.env.NO_SELECT ? null : await ensureRowSelection();
  await focusShell();
  const before = await snap();
  let measuredFrom = before;
  let chordPrecondition = null;
  const pre = rowId ? CHORD_PRECONDITIONS.get(String(rowId).toUpperCase()) : null;
  if (pre?.setup) {
    // A named setup action rather than a key press: the precondition itself is an
    // interaction (a context-menu command here) and must leave the shell clean.
    const setup = await runChordSetup(pre.setup, before);
    await focusShell();
    measuredFrom = await snap();
    chordPrecondition = { setup: pre.setup, note: pre.note, ...setup, setup_activation: activationReasons(before, measuredFrom, nativeDialogs) };
    apiWrites = [];
    nativeDialogs = [];
  } else if (pre) {
    await pressCombo(normalizeCombo(pre.sequence));
    await sleep(500);
    // Compare the measured chord against the state the setup left behind, so a
    // notice or highlight raised by the setup press is not credited to this chord.
    measuredFrom = await snap();
    chordPrecondition = { setup: pre.sequence, note: pre.note, setup_activation: activationReasons(before, measuredFrom, nativeDialogs) };
    // The measured chord owns its own evidence: drop what the setup press wrote.
    apiWrites = [];
    nativeDialogs = [];
  }
  /* Harness fix (CHORD_CLAIMED_NO_COMMAND / false api-write): two timing defects
     made the chord verdicts unreliable. (1) apiWrites was cleared at the top of the
     probe, so a write caused by the row selection or the baseline reset (the
     /api/projects/.../open call stage30 recorded against Ctrl+X) was credited to the
     chord. (2) press() settles 420 ms, which is shorter than a command that posts and
     then re-reads the workspace, so Paste was measured before the app had answered.
     The ledgers are now cleared at the instant the measured key goes down, and the
     state is read once immediately and again after the command has had time to run. */
  apiWrites = [];
  nativeDialogs = [];
  await pressCombo(combo);
  const immediate = await snap();
  await sleep(1800);
  const after = await snap();
  const changed = [];
  for (const k of Object.keys(after)) {
    if (JSON.stringify(measuredFrom[k]) !== JSON.stringify(after[k])) changed.push(`${k}: ${JSON.stringify(measuredFrom[k])} -> ${JSON.stringify(after[k])}`);
  }
  let layoutCleanup = null;
  if (pre?.setup === "hide-column" && (after.columnCount ?? -1) < (before.columnCount ?? -1)) {
    // Ctrl+Z did not restore the column, so the layout is still dirty. Put it back
    // through the app's own dialog before the next row is measured.
    layoutCleanup = await restoreHiddenColumns();
  }
  // Harness fix: focus movement is not execution. The verdict now comes from the
  // same activation channels the cascade probe uses, so a chord that only moves
  // focus stays a finding instead of scoring as an effect.
  const activation = [...activationReasons(measuredFrom, after, nativeDialogs), ...(apiWrites.length ? ["api-write"] : [])];
  const decisiveChord = activation.filter((r) => !r.startsWith("menu-switch"));
  const effect = decisiveChord.length ? `EXECUTED_${decisiveChord[0].split(":")[0].toUpperCase().replace(/[^A-Z]/g, "")}`
    : changed.length > 0 ? "STATE_CHANGED_UNATTRIBUTED"
    : "NO_EFFECT";
  const result = {
    label: combo.label, key: combo.key, code: combo.code, modifiers: combo.modifiers, context, effect,
    state_before: { active_window: before.activeWindow, open_windows: before.openWindows, admin_tab: before.adminTab, detail_tab: before.detailTab ?? null, drawers: before.drawers ?? [], opens: (before.opens ?? []).length },
    state_after: { active_window: after.activeWindow, open_windows: after.openWindows, admin_tab: after.adminTab, detail_tab: after.detailTab ?? null, drawers: after.drawers ?? [], opens: (after.opens ?? []).length },
    activation, native_dialogs: [...nativeDialogs], selection_precondition: selection,
    window_precondition: wantedWindow ? { window: wantedWindow, via: windowPrecondition, active_after_setup: before.activeWindow } : null,
    chord_precondition: chordPrecondition,
    layout_cleanup: layoutCleanup,
    settle_ms: 1800,
    immediate_activation: activationReasons(measuredFrom, immediate, []),
    api_writes_seen: [...apiWrites],
    changes: changed, api_writes: [...apiWrites]
  };
  await closeEverything();
  const closed = await snap();
  if (closed.dialogs.length) {
    await page.evaluate(`(() => { document.querySelectorAll("dialog[open] form[method=\\"dialog\\"] button[type=\\"submit\\]").forEach((b) => b.click()); return true; })()`);
    await sleep(250);
  }
  return result;
}

function loadExisting(name) {
  const file = join(OUT, name);
  if (!existsSync(file)) return null;
  try { return JSON.parse(readFileSync(file, "utf8")); } catch { return null; }
}

async function runKeysPhase() {
  await noteBaseline();
  const previous = loadExisting("key-probes.json");
  const out = Array.isArray(previous) ? previous : [];
  const done = new Set(out.filter((e) => !e.skipped && !redoWants(e.row)).map((e) => e.row));
  for (const row of DIRECT) {
    if (done.has(row.row_id)) continue;
    const combo = normalizeCombo(row.sequence);
    if (!combo.windowsVirtualKeyCode && combo.key.length > 1) {
      out.push({ row: row.row_id, sequence: row.sequence, command: row.command, skipped: `UNMAPPED_KEYCODE ${combo.key}` });
      continue;
    }
    const r = await probeCombo(combo, "grid focus / shell focus", row.row_id);
    const at = out.findIndex((e) => e.row === row.row_id);
    const entry = { row: row.row_id, pdf_page: row.pdf_page, printed_page: row.printed_page, menu: row.menu, sequence: row.sequence, help_command: row.command, ...r };
    if (at >= 0) out[at] = entry;
    else out.push(entry);
    log(`  ${row.row_id} ${row.sequence} (${row.command}) -> ${r.effect}${r.api_writes.length ? " " + r.api_writes.join(",") : ""}`);
    store("key-probes.json", out);
  }
  store("key-probes.json", out);
  if (out.length >= DIRECT.length) store("keys-DONE.json", { rows: out.length, at: new Date().toISOString() });
  log(`  key probes recorded: ${out.length}/${DIRECT.length}`);
  return out;
}

/* ----------------------------------------------------------- Stage 2: cascades */

async function cascadeProbe(menuLetter, itemLetter, opts = {}) {
  apiWrites = [];
  nativeDialogs = [];
  let selection = process.env.NO_SELECT ? null : await ensureRowSelection(opts.multi);
  await focusShell();
  let before = await resetToBaseline();
  if (selection && Number(before?.selectedRows ?? 0) < (opts.multi ? 2 : 1)) {
    /* resetToBaseline() reloads when the workspace drifted, and a reload drops the selection this
       row is gated on - the range case used to be re-established, the single-row case was not. That
       is why K018 (Alt-E, T Cut) came out of the stage47 sweep with `selection_precondition.selected:
       0`, `state_before.selected_rows: 0` and a disabled `edit.cut` reading "Select an activity in
       the grid", while K017 and K019 on either side of it measured selected=1: the precondition was
       lost between the click and the snapshot, not refused by the product. Re-establish whatever this
       row asked for and take the comparison snapshot afterwards, so the selection is part of the
       baseline and cannot be credited to the letter. If the re-establishment also reads 0 the dump
       says so, and the row is then a precondition the harness cannot set rather than a command that
       does not run. */
    selection = await ensureRowSelection(opts.multi);
    before = await snap();
    if (selection) selection.re_established_after_reset = true;
  }
  /* Harness fix (KB-04): a state precondition has to survive the probe's own setup. The en loop
     prepares the state (ROW_PRECONDITIONS), pins it as this row's baseline, and only then runs the
     selection and the reset - and on Expand All (K056, Alt-V, E) that order put the tree back the way
     it was: the stage47 record carries `precondition_setup.applied: true` while
     `state_before.layout.collapsedBranches` reads 0, because clicking A100 in a collapsed grid
     expands the branch that holds it. The row then had nothing left to expand and the letter was
     graded on a baseline its own setup had undone. Re-applying the item after the selection and the
     reset puts the precondition under the snapshot the sequence is measured from; all three entries
     are idempotent (collapse-all, top-table-gantt, bottom-none), so a second application cannot
     overshoot the state the first one set. */
  const setupReapplied = opts.setup ? await runMenuItem(opts.setup.menu, opts.setup.item) : null;
  if (opts.setup) before = await snap();
  /* Harness fix (KB-04): a window rotation has to be the last thing the setup does.
     The en loop used to rotate the workspace and then re-probe, and the re-probe opened with
     its own resetToBaseline(), which put the documented window back where it was. K059
     (Alt-P, A, modelled to open window "schedule", which the baseline already had active) is
     the proof in the stage47 sweep: its record carries `rotated_precondition: {switched_to:
     "project"}` while `state_before.active_window` still reads "schedule" - the rotation was
     measured against the state it had just undone, so the row kept the no-delta reading it was
     rotated to escape. The switch now happens inside the probe, after the baseline reset and
     the selection re-arm, and the comparison snapshot is taken from the rotated state, so the
     delta the letter produces is the delta the row is graded on. */
  let rotatedTo = null;
  if (opts.rotateAway) {
    rotatedTo = await rotateAwayFromWindow(opts.rotateAway);
    if (rotatedTo) before = await snap();
  }
  // Order A: hold Alt for the menu letter, release, then press the item letter.
  await press(menuLetter, `Key${menuLetter.toUpperCase()}`, LETTER[menuLetter], ALT, 500);
  const afterMenu = await snap();
  const openPopup = (afterMenu.popups ?? [])[0] ?? null;
  const accessRows = openPopup ? JSON.parse(await page.evaluate(`(() => {
    const p = document.querySelector('[data-desktop-popup=${JSON.stringify(openPopup)}]');
    if (!p) return "[]";
    const rows = [...p.querySelectorAll("[data-desktop-item],[data-desktop-submenu-trigger]")].filter((i) => i.closest("[data-desktop-popup],[data-desktop-submenu-popup]") === p).map((i) => ({
      id: i.dataset.desktopItem ?? i.dataset.desktopSubmenuTrigger ?? null,
      access: i.dataset.desktopItemAccess ?? null,
      command: i.dataset.desktopCommand ?? null,
      window: i.dataset.desktopWindow ?? null,
      submenu: i.dataset.desktopSubmenu ?? null,
      disabled: i.hasAttribute("disabled") || i.getAttribute("aria-disabled") === "true",
      reason: (i.querySelector(".cp-menubar-item-reason")?.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 90) || null,
    }));
    return JSON.stringify(rows.filter((i) => i.access === ${JSON.stringify(itemLetter)}));
  })()`)) : [];
  await armKeyRecorder();
  apiWrites = [];
  nativeDialogs = [];
  await press(itemLetter, `Key${itemLetter.toUpperCase()}`, LETTER[itemLetter], 0, 600);
  const afterPlain = await snap();
  const keysPlain = await readKeyRecorder();
  const dialogsPlain = [...nativeDialogs];
  // Order B: the P6 literal reading (Alt held for both letters).
  await closeEverything();
  await focusShell();
  await press(menuLetter, `Key${menuLetter.toUpperCase()}`, LETTER[menuLetter], ALT, 450);
  await armKeyRecorder();
  apiWrites = [];
  nativeDialogs = [];
  await press(itemLetter, `Key${itemLetter.toUpperCase()}`, LETTER[itemLetter], ALT, 600);
  const afterAltBoth = await snap();
  const keysAlt = await readKeyRecorder();
  const dialogsAlt = [...nativeDialogs];
  await closeEverything();
  const menuOpened = afterMenu.popups.length > 0 || afterMenu.dialogs.length > 0 || afterMenu.focus !== before.focus;
  const activated = (after, dialogs) => {
    const reasons = activationReasons(before, after, dialogs, afterMenu);
    if (apiWrites.length > 0) reasons.push("api-write");
    return reasons;
  };
  const viaPlain = activated(afterPlain, dialogsPlain);
  const viaAlt = activated(afterAltBoth, dialogsAlt);
  // Harness fix: with Alt held for both letters the shell's top-level mnemonic
  // wins, so the popup that appears belongs to another menu. That is a menu
  // switch, not this Help row executing, and must not carry the verdict.
  const decisive = (list) => list.filter((r) => !r.startsWith("menu-switch"));
  /* Harness fix (KB-04, measured on gitHead 19dfd040b): a letter has to exist before its
     press can be credited with running the Help row it names. The re-stage swept 114 rows and
     17 of them (the whole Alt-N family, Help's Navigator rows) recorded `command_executed: true`
     while `menu_opened_by_first_key: false` and `item_rows_for_second_key: []` - the flyout never
     opened, no row answered the letter, and the only channel that moved was a node count
     (dom-structure:15331->15365 on every one of them, plus a menu-switch the rule already
     discards). Same-page churn therefore scored as execution because activationReasons() credits
     a node delta whenever no popup or dialog churned, and with no flyout there is nothing to
     churn. stage41 read 16 of these 17 as NO_EFFECT, so the churn source arrived with the build,
     not with the rule: the quietSurfaces guard was written against a flyout closing, and it has
     nothing to say about a page that repaints on its own. The chord branch of the matrix already
     treats a bare node delta as weak evidence; this makes the cascade phase refuse to *record*
     it as an execution in the first place. Rows whose letter did resolve are untouched, so a
     real command keeps its credit: K113 (Alt-H, O) still measures
     new-tab:https://docs.oracle.com/cd/G48902_01/client_help/en_US/schedulingprojects.htm. */
  const popupOpened = afterMenu.popups.length > 0 || afterMenu.dialogs.length > 0;
  const letterExists = popupOpened || accessRows.length > 0;
  const executed = letterExists && (decisive(viaPlain).length > 0 || decisive(viaAlt).length > 0);
  // Page churn that cannot be attributed to this row stays visible as its own verdict rather
  // than disappearing: a reader of the dump sees that something moved and why it was not booked.
  const churned = decisive(viaPlain).length > 0 || decisive(viaAlt).length > 0;
  return {
    sequence: `Alt-${menuLetter.toUpperCase()}, ${itemLetter.toUpperCase()}`,
    selection_precondition: selection,
    rotated_to: rotatedTo,
    setup_reapplied: setupReapplied,
    // Harness fix: rows whose target state the workspace already held (a window
    // that is active, a layout already switched) produce a zero delta. Recording
    // the pre-state lets the matrix classify those as "already in the documented
    // state" instead of calling a working command inert.
    state_before: {
      active_window: before.activeWindow, open_windows: before.openWindows, admin_tab: before.adminTab,
      detail_tab: before.detailTab ?? null, detail_tabs: before.detailTabs ?? [],
      drawers: before.drawers ?? [], opens: (before.opens ?? []).length,
      selected_id: before.selectedId ?? null, selected_rows: before.selectedRows ?? 0, focus_row: before.focusRowId ?? null,
      layout: before.layout ? { top: before.layout.top, bottom: before.layout.bottom, detailsHidden: before.layout.detailsHidden,
        detailsCollapsed: before.layout.detailsCollapsed, timescale: before.layout.timescale, ticks: before.layout.ticks,
        collapsedBranches: before.layout.collapsedBranches, ganttHidden: before.layout.ganttHidden, lineNumbers: before.layout.lineNumbers } : null,
    },
    menu_opened_by_first_key: menuOpened,
    menu_open_state: { popups: afterMenu.popups, focus: afterMenu.focus },
    item_rows_for_second_key: accessRows,
    second_key_order_A: {
      focus: afterPlain.focus,
      dialogs: afterPlain.dialogs,
      active_window: afterPlain.activeWindow,
      open_windows: afterPlain.openWindows,
      admin_tab: afterPlain.adminTab,
      detail_tab: afterPlain.detailTab ?? null, detail_tabs: afterPlain.detailTabs ?? [],
      drawers: afterPlain.drawers ?? [],
      opens: (afterPlain.opens ?? []).length,
      selected_id: afterPlain.selectedId ?? null, selected_rows: afterPlain.selectedRows ?? 0, focus_row: afterPlain.focusRowId ?? null,
      layout: afterPlain.layout ? { top: afterPlain.layout.top, bottom: afterPlain.layout.bottom, detailsHidden: afterPlain.layout.detailsHidden,
        detailsCollapsed: afterPlain.layout.detailsCollapsed, timescale: afterPlain.layout.timescale, ticks: afterPlain.layout.ticks,
        collapsedBranches: afterPlain.layout.collapsedBranches, ganttHidden: afterPlain.layout.ganttHidden, lineNumbers: afterPlain.layout.lineNumbers } : null,
      api_writes: [...apiWrites],
      native_dialogs: dialogsPlain,
      keys: keysPlain,
      activation: viaPlain,
    },
    second_key_order_B_alt_held: {
      focus: afterAltBoth.focus,
      dialogs: afterAltBoth.dialogs,
      active_window: afterAltBoth.activeWindow,
      open_windows: afterAltBoth.openWindows,
      admin_tab: afterAltBoth.adminTab,
      layout: afterAltBoth.layout ? { top: afterAltBoth.layout.top, bottom: afterAltBoth.layout.bottom, detailsHidden: afterAltBoth.layout.detailsHidden,
        detailsCollapsed: afterAltBoth.layout.detailsCollapsed, timescale: afterAltBoth.layout.timescale, ticks: afterAltBoth.layout.ticks,
        collapsedBranches: afterAltBoth.layout.collapsedBranches, ganttHidden: afterAltBoth.layout.ganttHidden, lineNumbers: afterAltBoth.layout.lineNumbers } : null,
      native_dialogs: dialogsAlt,
      keys: keysAlt,
      activation: viaAlt,
    },
    second_key_consumed: keysPlain.some((k) => k.key.toLowerCase() === itemLetter && k.prevented)
      || keysAlt.some((k) => k.key.toLowerCase() === itemLetter && k.prevented),
    command_executed: executed,
    activation: [...new Set([...viaPlain, ...viaAlt])],
    verdict: executed ? `EXECUTED_${[...new Set([...viaPlain, ...viaAlt])][0].toUpperCase().replace(/[^A-Z]/g, "")}`
      : churned ? "STATE_CHANGED_UNATTRIBUTED"
      : menuOpened ? "MENU_ONLY_NO_EXECUTION" : "NO_EFFECT",
  };
}

async function runEnPhase() {
  // The cascade verdicts are read against Help's English row names, and the
  // workspace boots Persian/RTL, so the phase pins the locale before measuring.
  const pinned = await setWorkspaceLocale("en");
  const localeState = await snap();
  log(`  locale pinned: ${pinned} -> doc ${localeState.lang}/${localeState.dir}`);
  const out = loadExisting("en-cascades.json") ?? { menu_model: null, cascades: [], cascades_by_letter: [], items: [] };
  out.items = out.items ?? [];
  out.persona = out.persona ?? (process.env.PROBE_PERSONA || "Planner").toLowerCase();
  // Harness fix: a forced re-measurement has to refresh the menu dumps too. The
  // nested binding is read from those dumps, so carrying the pre-fix copy forward
  // would judge a row the product now models against a menu that no longer exists.
  /* Harness fix (KB-04): refresh the dumps the redo rows belong to - not the whole file, and not
     whichever persona last wrote it. Clearing every entry meant a redo of four planner rows re-read
     only the seven planner menus and wrote the stage file back with eight fewer dumps (15 -> 7: every
     project_administrator menu was dropped, and 72 KB of measured submenu rows left the evidence
     file that the register cites as the complete sweep). Reading the target persona out of
     out.persona is the same bug one level down: the last writer is the administrator sweep, so a
     planner redo would drop admin dumps it never re-measured. The persona therefore comes from the
     rows named in REDO_ROWS, through the same redoWants matching the sweep uses. */
  const redoPersonas = REDO.size
    ? new Set(HOT.filter((row) => redoWants(row.row_id)).map((row) => (String(row.menu ?? "").trim() === "Admin" ? "project_administrator" : "planner")))
    : null;
  if (redoPersonas) {
    const kept = (out.items ?? []).filter((item) => !redoPersonas.has(`${item.persona ?? "planner"}`));
    log(`  forced redo (${[...REDO].join(",")}) -> ${[...redoPersonas].join(",")} item dumps re-read, `
      + `${(out.items ?? []).length - kept.length} dropped of ${(out.items ?? []).length} kept ${kept.length}`);
    out.items = kept;
    out.menu_model = null;
  }
  const doneMenus = new Set(out.items.map((item) => `${item.persona ?? "planner"}:${item.menu}`));

  // Menu bar model for the signing-in persona.
  if (!out.menu_model) out.menu_model = await readMenuModel();
  log(`  top-level menus: ${out.menu_model.map((m) => `${m.id}(${m.accesskey ?? "-"})`).join(" ")}`);

  // Full item dump for every menu the planner persona can see.
  const adminPlans = plansFor(HOT.filter((row) => row.menu === "Admin"));
  const primaryPlans = plansFor(HOT.filter((row) => row.menu !== "Admin"));
  for (const menu of out.menu_model) {
    if (doneMenus.has(`planner:${menu.id}`)) continue;
    out.items.push(await dumpMenu(menu, "planner"));
    doneMenus.add(`planner:${menu.id}`);
    store("en-cascades.json", out);
  }
  log(`  menu items read: ${out.items.reduce((n, m) => n + m.count, 0)} across ${out.items.length} menus, `
    + `${out.items.reduce((n, m) => n + (m.submenus ?? []).reduce((s, x) => s + x.items.length, 0), 0)} submenu rows`);

  // Full sweep of the Help hot-key register. The earlier pass measured two rows
  // per menu and let the matrix builder extrapolate the verdict to the rest,
  // which turned untested rows into findings.
  // KB-04: the redo gate is scoped to the persona that owns the rows being re-measured. The
  // attempt that lost the sweep ran PHASES=en with REDO_ROWS set to four planner rows and this
  // condition forced the administrator pass again too; it died mid-way on
  // "PHASE_ERROR en: WAIT_TIMEOUT: baseline reset" after rewriting the cascade file.
  if (!out.primary_swept || (redoPersonas && redoPersonas.has("planner"))) {
    out.persona = "planner";
    await sweepPlans(primaryPlans, out);
    out.primary_swept = true;
    store("en-cascades.json", out);
  }

  // The Admin menu only exists for a project administrator, so its six Help rows
  // are measured under the role that is allowed to use them rather than recorded
  // as a product defect against a planner.
  if (adminPlans.length && (!out.admin_swept || (redoPersonas && redoPersonas.has("project_administrator")))) {
    await login("Project administrator");
    // Harness fix: a fresh login restores the locale the shared browser profile
    // last stored, and the search phase switches it while verifying the command
    // index. The dumps are read against Help's English row names, so the locale is
    // pinned again here instead of carrying another language's reason text into an
    // English evidence file (stage 27 recorded German disabled reasons this way).
    const repinned = await setWorkspaceLocale("en");
    const adminLocale = await snap();
    out.admin_locale = { pinned: repinned, lang: adminLocale.lang, dir: adminLocale.dir };
    log(`  administrator locale re-pinned: ${repinned} -> ${adminLocale.lang}/${adminLocale.dir}`);
    out.persona = "project_administrator";
    out.menu_model_admin = await readMenuModel();
    log(`  project administrator menus: ${out.menu_model_admin.map((m) => `${m.id}(${m.accesskey ?? "-"})`).join(" ")}`);
    for (const menu of out.menu_model_admin) {
      if (doneMenus.has(`project_administrator:${menu.id}`)) continue;
      out.items.push(await dumpMenu(menu, "project_administrator"));
      doneMenus.add(`project_administrator:${menu.id}`);
      store("en-cascades.json", out);
    }
    await sweepPlans(adminPlans, out);
    out.admin_swept = true;
    store("en-cascades.json", out);
  }

  const expected = primaryPlans.length + adminPlans.length;
  if (out.cascades_by_letter.length >= expected) {
    store("en-DONE.json", {
      items: out.items.length,
      submenu_rows: out.items.reduce((n, m) => n + (m.submenus ?? []).reduce((s, x) => s + x.items.length, 0), 0),
      cascades: out.cascades.length, letter_cascades: out.cascades_by_letter.length, expected, at: new Date().toISOString(),
    });
  }
  log(`  en phase: menus ${out.items.length}, sequences ${out.cascades.length}, rows ${out.cascades_by_letter.length}/${expected}`);
  return out;
}

/** Reads the top-level menu bar model, including the menu access key. */
async function readMenuModel() {
  return JSON.parse(await page.evaluate(`(() => {
    return JSON.stringify([...document.querySelectorAll("[data-desktop-menu]")].map((m) => ({
      id: m.dataset.desktopMenu,
      accesskey: m.dataset.desktopAccess || m.accessKey || null,
      label: (m.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 40),
      disabled: Boolean(m.disabled),
      title: m.title || null
    })));
  })()`));
}

/** Opens one menu and records every row plus the rows of each submenu it owns. */
async function dumpMenu(menu, persona) {
  await closeEverything();
  await page.evaluate(`(() => { document.querySelector('[data-desktop-menu="${menu.id}"]')?.click(); return true; })()`);
  await sleep(320);
  let items = JSON.parse(await page.evaluate(`(() => {
    const p = document.querySelector('[data-desktop-popup="${menu.id}"]');
    if (!p) return "[]";
    // The flyout markup lives inside the parent popup, so a row only belongs to
    // this menu when no submenu popup owns it.
    const rows = [...p.querySelectorAll("[data-desktop-item],[data-desktop-submenu-trigger]")].filter((i) => i.closest("[data-desktop-submenu-popup]") === null);
    return JSON.stringify(rows.map((i) => ({
      id: i.dataset.desktopItem ?? i.dataset.desktopSubmenuTrigger ?? null,
      label: (i.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 60),
      access: i.dataset.desktopItemAccess ?? null,
      command: i.dataset.desktopCommand ?? null,
      window: i.dataset.desktopWindow ?? null,
      disabled: i.hasAttribute("disabled") || i.getAttribute("aria-disabled") === "true",
      reason: (i.querySelector(".cp-menubar-item-reason")?.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 90) || null,
      submenu: Boolean(i.dataset.desktopSubmenu ?? i.getAttribute("aria-haspopup")),
    })));
  })()`));
  // Second level: Help documents three-key hot keys such as Alt-E, I, R, so the
  // submenu rows and their access letters have to be measured, not assumed.
  const submenus = [];
  for (const row of items.filter((item) => item.submenu)) {
    const opened = await page.evaluate(`(() => {
      const trigger = document.querySelector('[data-desktop-popup="${menu.id}"] [data-desktop-submenu-trigger=${JSON.stringify(row.id)}]')
        ?? document.querySelector('[data-desktop-popup="${menu.id}"] [data-desktop-item=${JSON.stringify(row.id)}]');
      if (!trigger) return false;
      trigger.click();
      return Boolean(document.querySelector("[data-desktop-submenu-popup]:not([hidden])"));
    })()`);
    if (!opened) { submenus.push({ parent: row.id, items: [], error: "SUBMENU_NOT_OPENED" }); continue; }
    await sleep(300);
    const children = JSON.parse(await page.evaluate(`(() => {
      const p = document.querySelector("[data-desktop-submenu-popup]:not([hidden])");
      if (!p) return "[]";
      return JSON.stringify([...p.querySelectorAll("[data-desktop-item],[data-desktop-submenu-trigger]")].filter((i) => i.closest("[data-desktop-popup],[data-desktop-submenu-popup]") === p).map((i) => ({
        id: i.dataset.desktopItem ?? i.dataset.desktopSubmenuTrigger ?? null,
        label: (i.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 60),
        access: i.dataset.desktopItemAccess ?? null,
        command: i.dataset.desktopCommand ?? null,
        window: i.dataset.desktopWindow ?? null,
        disabled: i.hasAttribute("disabled") || i.getAttribute("aria-disabled") === "true",
        reason: (i.querySelector(".cp-menubar-item-reason")?.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 90) || null,
      })));
    })()`));
    submenus.push({ parent: row.id, parentAccess: row.access, items: children });
    await press("Escape", "Escape", 27, 0, 200);
  }
  await closeEverything();
  return { menu: menu.id, accesskey: menu.accesskey, persona, count: items.length, items, submenus };
}

/** Splits each Help hot-key sequence into its menu letter and following letters. */
function plansFor(rows) {
  const plans = [];
  for (const row of rows) {
    const menuLetter = (row.sequence.match(/Alt-([A-Za-z])/i) ?? [])[1]?.toLowerCase();
    if (!menuLetter) continue;
    const letters = [...row.sequence.matchAll(/,\s*([A-Za-z])/g)].map((match) => match[1].toLowerCase());
    if (!letters.length) continue;
    plans.push({ row, menuLetter, first: letters[0], rest: letters.slice(1) });
  }
  return plans;
}

/**
 * Runs one menu row without recording a measurement, so a later row can be
 * judged from the state Help writes it against. The row is clicked through the
 * same menu model the keyboard drives, and the popup is closed again afterwards.
 */
async function runMenuItem(menuId, itemId) {
  await focusShell();
  await page.evaluate(`(() => { document.querySelector('[data-desktop-menu=${JSON.stringify(menuId)}]')?.click(); return true; })()`);
  await sleep(380);
  const clicked = await page.evaluate(`(() => {
    const popup = document.querySelector('[data-desktop-popup=${JSON.stringify(menuId)}]');
    const row = popup && popup.querySelector('[data-desktop-item=${JSON.stringify(itemId)}]');
    if (!row || row.hasAttribute("disabled") || row.getAttribute("aria-disabled") === "true") return false;
    row.click();
    return true;
  })()`);
  await sleep(650);
  await closeEverything();
  return clicked;
}

/**
 * Harness fix (CHORD_CLAIMED_NO_COMMAND): Help writes some View rows against a
 * state the workspace does not always start in. "Expand All" (p.44) has nothing
 * to open when no band is collapsed, and "Zoom" changes a timescale that only
 * exists while the Gantt is drawn - the snapshot reads .cp-gantt-axis, which is
 * absent otherwise. Measured from any other state both commands are honest
 * no-ops, and the matrix would call a working command dead. The probe therefore
 * creates the precondition Help assumes and records that it did; the measurement
 * itself is untouched - same keys, same deltas, same verdict rules.
 */
const ROW_PRECONDITIONS = new Map([
  ["Expand All", { menu: "view", item: "view.collapse-all", note: "collapsed every WBS band first (Help: Alt+V, C)" }],
  ["Zoom", { menu: "view", item: "view.top-table-gantt", note: "made the Gantt visible first so a timescale exists (Help: View > Top of Window)" }],
  // Harness fix (CHORD_CLAIMED_NO_COMMAND on Alt+V, H): the workspace already shows
  // Activity Details on the bottom, so Help's Show on Bottom row leaves no delta to
  // read. Hiding the bottom pane first turns the key press into a measurable switch;
  // the expected outcome is unchanged.
  ["Show on Bottom", { menu: "view", item: "view.bottom-none", note: "cleared the bottom pane first (Help: Alt+V, H restores Activity Details)" }],
  /* Harness fix (KB-04, measured on gitHead 19dfd040b): Help gives Alt+V, H to two View rows -
     "Show on Bottom" (K042) and "Hint Help" (K053) - and CUBI answers the letter with
     view.bottom-details, so both rows share one sequence. When only the first row carried the
     precondition, the second was measured from an unprepared pane: K053's fresh record read
     {row on H: view.bottom-details, keys [{key: h, prevented: true}], activation [menu-switch:help]}
     - the same letter, the same build, and no delta, because the bottom pane was already on
     Details. A shared sequence has to be measured from the shared prepared state; the collision
     itself (which row the letter really carries) stays in the register's cell prose. */
  ["Hint Help", { menu: "view", item: "view.bottom-none", note: "cleared the bottom pane first because Alt+V, H answers view.bottom-details, the row K042 documents (Help: View > Hint Help is modelled on view.fields)" }],
]);

/**
 * Three-key rows whose whole documented effect is a tab inside the Activity Details pane. Measured
 * from a pane that already shows that tab, the press cannot produce a delta, so the pane is moved
 * off it first through the tab's own button. Keyed by Help's caption, like ROW_PRECONDITIONS.
 */
const NESTED_TAB_PRECONDITIONS = new Map([
  ["Activity Codes", { tab: "general", lands: "codes", note: "moved the Activity Details pane off its Codes tab first (Help: Alt+E, I, C selects Codes)" }],
]);

/** Probes every planned row, sharing one measurement per identical sequence. */
/* Harness fix (the range precondition never applied to K032): MULTI_COMMANDS names CUBI command
   ids, but the Help register's `command` column holds the documented caption ("Unlink Activities"),
   so the set was tested against the wrong string and the row was measured on one selection again.
   The command is now read from the runtime menu dump - the row that actually answers the letter -
   and the caption is kept as a fallback. */
function planWantsMulti(out, plan) {
  if (!MULTI_SELECT_COMMANDS.size) return false;
  const block = (out.items ?? []).find((b) => String(b.accesskey ?? b.menu ?? "").toLowerCase() === String(plan.menuLetter).toLowerCase())
    ?? (out.items ?? []).find((b) => String(b.menu ?? "").toLowerCase() === String(plan.row.menu ?? "").toLowerCase());
  const row = (block?.items ?? []).find((i) => String(i.access ?? "").toLowerCase() === String(plan.first).toLowerCase());
  const command = String(row?.command ?? "").trim();
  const caption = String(plan.row.command ?? "").trim().toLowerCase();
  return [...MULTI_SELECT_COMMANDS].some((v) => (command && command === v) || (caption && caption.includes(v.toLowerCase())));
}

async function sweepPlans(plans, out) {
  // The baseline the rows are measured against is taken once per persona, right
  // after the login that produced these plans (see resetToBaseline).
  await noteBaseline();
  // A re-run that only re-measures rows whose verdict depended on a harness
  // blind spot has to skip the resume cache for those rows, otherwise the old
  // measurement is copied forward and the fix is invisible.
  const byRow = new Map(out.cascades_by_letter.map((c) => [c.row, c]));
  for (const plan of plans) {
    const forced = redoWants(plan.row.row_id);
    const existing = byRow.get(plan.row.row_id);
    const needsNested = plan.rest.length > 0 && !(existing && existing.nested_probe);
    if (existing && !needsNested && !forced) continue;
    const key = `Alt-${plan.menuLetter.toUpperCase()}, ${plan.first.toUpperCase()}`;
    // Latest measurement of a shared sequence wins, so a forced re-probe is not
    // silently replaced by the older copy that stayed in the stage file.
    let r = forced ? undefined : [...out.cascades].reverse().find((c) => c.sequence === key);
    if (!r) {
      const pre = ROW_PRECONDITIONS.get((plan.row.command ?? "").trim());
      let precondition = null;
      let savedBaseline = null;
      if (pre) {
        const applied = await runMenuItem(pre.menu, pre.item);
        precondition = { item: pre.item, note: pre.note, applied };
        // The prepared state becomes this row's baseline, otherwise resetToBaseline
        // would reload the workspace and undo the precondition before measuring it.
        if (applied) {
          savedBaseline = PHASE_BASELINE;
          await noteBaseline();
        }
      }
      // KB-04: the item is applied a second time inside the probe (see cascadeProbe) because the
      // setup above runs before the selection click, and selecting a row in a collapsed grid
      // expands that row's branch. Whichever application is closer to the measurement is the one
      // the register cites.
      r = await cascadeProbe(plan.menuLetter, plan.first, { multi: planWantsMulti(out, plan), setup: pre ? { menu: pre.menu, item: pre.item } : null });
      if (precondition) r.precondition_setup = { ...precondition, applied: r.setup_reapplied ?? precondition.applied };
      if (savedBaseline) {
        PHASE_BASELINE = savedBaseline;
        await resetToBaseline();
      }
      {
        const win = windowTargetOf(r.item_rows_for_second_key);
        if (win && r.state_before?.active_window === win) {
          // KB-04: the switch moves into the probe (see cascadeProbe) so this row's own
          // resetToBaseline() cannot undo it. No row in this edition carries both a state
          // precondition and a window precondition, so the two are not combined here.
          r = await cascadeProbe(plan.menuLetter, plan.first, { multi: planWantsMulti(out, plan), rotateAway: win, setup: pre ? { menu: pre.menu, item: pre.item } : null });
          if (r.rotated_to) r.rotated_precondition = { already_active_window: win, switched_to: r.rotated_to };
          if (precondition) r.precondition_setup = { ...precondition, applied: r.setup_reapplied ?? precondition.applied };
        }
      }
      r.persona = out.persona;
      if (forced) r.re_measured = true;
      /* Harness fix (a re-measured row stayed PARTIAL in the deliverable): the forced probe
         appended its fresh measurement while the superseded one stayed in the stage file, and
         a consumer that matched the sequence from the front read the stale copy. A sequence
         now holds exactly one measurement - the newest - so a fix is never hidden behind the
         number it replaced. */
      const priorAt = out.cascades.reduce((acc, c, i) => (c.sequence === r.sequence ? i : acc), -1);
      if (priorAt >= 0) out.cascades[priorAt] = r;
      else out.cascades.push(r);
      store("en-cascades.json", out);
    }
    const entry = { ...r, row: plan.row.row_id, pdf_page: plan.row.pdf_page, printed_page: plan.row.printed_page,
      menu: plan.row.menu, persona: out.persona, help_command: plan.row.command, help_sequence: plan.row.sequence };
    if (plan.rest.length) {
      // Three-key rows (Alt-E, I, R): the submenu dump says whether the letter is
      // bound and the nested probe says whether it actually runs.
      const vacate = NESTED_TAB_PRECONDITIONS.get((plan.row.command ?? "").trim()) ?? null;
      entry.nested_letters = plan.rest;
      entry.nested_binding = nestedBinding(out.items, plan.menuLetter, plan.first, plan.rest[0]);
      try {
        entry.nested_probe = await nestedProbe(plan.menuLetter, plan.first, plan.rest[0], null, vacate);
        /* Harness fix (K027 was scored FAILED on its own precondition): that measurement
           recorded menu_opened_by_first_key=false and popups_after_second_key=[] - the Edit
           menu never opened, so nothing about the flyout or the third key could be true. A
           precondition the probe missed is not a product verdict, so the whole three-key
           sequence runs once more and the retry outcome is recorded either way. */
        if (entry.nested_probe.menu_opened_by_first_key === false) {
          await closeEverything();
          await sleep(600);
          const retry = await nestedProbe(plan.menuLetter, plan.first, plan.rest[0], null, vacate);
          if (retry.menu_opened_by_first_key === true) retry.nested_menu_retry = true;
          else retry.nested_menu_attempts_failed = 2;
          entry.nested_probe = retry;
        }
        {
          const win = windowTargetOf(entry.nested_probe.rows_for_nested_key);
          if (win && entry.nested_probe.state_before?.active_window === win) {
            entry.nested_probe = await nestedProbe(plan.menuLetter, plan.first, plan.rest[0], win, vacate);
            if (entry.nested_probe.rotated_to) {
              entry.nested_probe.rotated_precondition = { already_active_window: win, switched_to: entry.nested_probe.rotated_to };
            }
          }
        }
        entry.nested_probe.persona = out.persona;
      } catch (error) {
        entry.nested_probe = { sequence: `Alt-${plan.menuLetter.toUpperCase()}, ${plan.first.toUpperCase()}, ${plan.rest[0].toUpperCase()}`,
          verdict: "PROBE_FAILED", error: String(error?.message ?? error).slice(0, 160) };
      }
    }
    const at = out.cascades_by_letter.findIndex((c) => c.row === plan.row.row_id);
    if (at >= 0) out.cascades_by_letter[at] = entry;
    else out.cascades_by_letter.push(entry);
    byRow.set(plan.row.row_id, entry);
    log(`  ${plan.row.row_id} ${plan.row.sequence} (${plan.row.command}) -> ${entry.verdict}`
      + (entry.nested_binding ? ` nested=${entry.nested_binding}/${entry.nested_probe?.verdict ?? "unprobed"}` : ""));
    store("en-cascades.json", out);
  }
}

/**
 * Reports whether a nested letter is bound to a row in the submenu dump, so a
 * three-key Help row is judged on evidence rather than on the two-key probe.
 */
function nestedBinding(items, menuLetter, firstLetter, nestedLetter) {
  const menu = items.find((block) => block.accesskey === menuLetter);
  if (!menu) return "MENU_NOT_MODELLED";
  const parent = (menu.items ?? []).find((item) => item.access === firstLetter && item.submenu);
  if (!parent) return "PARENT_NOT_SUBMENU";
  const block = (menu.submenus ?? []).find((submenu) => submenu.parent === parent.id);
  if (!block) return "SUBMENU_NOT_READ";
  const child = block.items.find((item) => item.access === nestedLetter);
  if (!child) return "NESTED_LETTER_UNBOUND";
  return child.disabled ? "NESTED_BOUND_DISABLED" : (child.command || child.window) ? "NESTED_BOUND" : "NESTED_BOUND_NO_TARGET";
}

/**
 * window.print() is stubbed so a working Print command is measurable and the
 * headless renderer never blocks on a native print preview. The counter is kept
 * across re-renders; only a page reload resets it, which is why the probe
 * re-arms it after every login.
 */
async function armPrintStub() {
  await page.evaluate(`(() => {
    window.__cubiPrintCalls = window.__cubiPrintCalls ?? 0;
    window.__cubiOpenCalls = window.__cubiOpenCalls ?? [];
    if (window.print && window.print.__cubiStub === true) return window.__cubiPrintCalls;
    const stub = function print() { window.__cubiPrintCalls += 1; };
    stub.__cubiStub = true;
    window.print = stub;
    // The app's only window.open call is Help > Local Help, which discards the
    // return value, so recording the URL and handing back null measures the
    // command without spawning a tab the headless page cannot see.
    const openStub = function open(url) { window.__cubiOpenCalls.push(String(url ?? "")); return null; };
    openStub.__cubiStub = true;
    window.open = openStub;
    return window.__cubiPrintCalls;
  })()`);
}

/* ----------------------------------------------------------------------- main */

/**
 * Edit ▸ Assign cascade, measured as a family instead of row by row.
 *
 * The per-row cascade probe reads only the row that answers the third key, so it could not
 * show why Help's Predecessors and Successors rows (Alt+E, I, P / S) came back disabled while
 * an activity was selected, while Resources - gated by the very same capability - was not.
 * This phase opens the flyout once per letter, dumps every row with its own gating reason,
 * then presses the letter and records the effect, so the matrix can tell a real product gate
 * from a precondition the probe lost.
 */
async function runAssignPhase() {
  const letters = process.env.ASSIGN_LETTERS ? process.env.ASSIGN_LETTERS.split("") : ["r", "o", "c", "p", "s"];
  /* The phase walks the flyout by the row's own letter, while NESTED_TAB_PRECONDITIONS is keyed on
     Help's caption (like ROW_PRECONDITIONS), so the two are joined here rather than by id: stage47's
     first assign leg read `ran=nothing` for Alt-E, I, C because the pane was already on Codes. */
  const captionFor = { r: "Resources", o: "Roles", c: "Activity Codes", p: "Predecessors", s: "Successors" };
  const records = [];
  for (const letter of letters) {
    await resetToBaseline();
    const selection = process.env.NO_SELECT ? null : await ensureRowSelection();
    await focusShell();
    const vacate = NESTED_TAB_PRECONDITIONS.get(captionFor[letter] ?? "") ?? null;
    const tabPrecondition = vacate ? await vacateDetailTab(vacate) : null;
    await press("e", "KeyE", LETTER.e, ALT, 500);
    const menuState = await snap();
    await press("i", "KeyI", LETTER.i, 0, 600);
    const flyoutState = await snap();
    const rows = await readFlyoutRows("*");
    const row = rows.find((r) => r.access === letter) ?? null;
    await armKeyRecorder();
    apiWrites = [];
    nativeDialogs = [];
    const before = await snap();
    await press(letter, `Key${letter.toUpperCase()}`, LETTER[letter], 0, 900);
    const after = await snap();
    const keys = await readKeyRecorder();
    const writes = [...apiWrites];
    const activation = activationReasons(before, after, nativeDialogs.slice());
    if (writes.length) activation.push("api-write");
    await closeEverything();
    records.push({
      sequence: `Alt-E, I, ${letter.toUpperCase()}`,
      selection_precondition: selection,
      tab_precondition: tabPrecondition,
      state_before: { active_window: before.activeWindow, detail_tab: before.detailTab ?? null, detail_tabs: before.detailTabs ?? [], layout: before.layout ?? null },
      state_after: { active_window: after.activeWindow, detail_tab: after.detailTab ?? null, detail_tabs: after.detailTabs ?? [], layout: after.layout ?? null },
      edit_menu_popups: menuState.popups,
      flyout_popups: flyoutState.popups,
      selected_rows_at_flyout: flyoutState.selectedRows,
      selected_id_at_flyout: flyoutState.selectedId,
      flyout_rows: rows,
      row_for_letter: row,
      key_record: keys,
      activation,
      executed: activation.filter((r) => !r.startsWith("menu-switch")).length > 0,
      focus_after: after.focus,
      active_window_after: after.activeWindow,
    });
    log(`  Alt-E, I, ${letter.toUpperCase()}: flyout=${flyoutState.popups.includes("edit.assign")} rows=${rows.length} this=${row ? `${row.id}${row.disabled ? "(disabled:" + (row.reason || "no reason") + ")" : ""}` : "none"} tab=${tabPrecondition ? `${tabPrecondition.active_before}->${tabPrecondition.active_after ?? tabPrecondition.wants}` : "-"} ran=${activation.join("+") || "nothing"}`);
  }
  store("assign-cascade.json", { at: new Date().toISOString(), persona: (process.env.PROBE_PERSONA || "Planner").toLowerCase(), records });
  return records;
}

async function main() {
  await startRuntime();
  await startChrome();
  await login();
  await armPrintStub();
  const initial = await snap();
  log(`  booted: locale=${initial.lang}/${initial.dir} rows=${initial.visibleRows}`);
  store("boot-state.json", initial);

  const summary = { baseUrl, initial, ran: [], baseline_resets: BASELINE_RESETS };
  for (const phase of PHASES) {
    log(`--- phase ${phase} ---`);
    try {
      if (phase === "search") await runPass();
      else if (phase === "keys") await runKeysPhase();
      else if (phase === "en") await runEnPhase();
      else if (phase === "catalogue") await runCataloguePhase();
      else if (phase === "ctxmenu") await runContextMenuPhase();
      else if (phase === "assign") await runAssignPhase();
      else if (phase === "resetfam") await runResetFamilyPhase();
      summary.ran.push({ phase, status: "ok" });
    } catch (error) {
      const message = String(error?.stack ?? error);
      summary.ran.push({ phase, status: "error", error: message.split("\n").slice(0, 3).join(" | ") });
      store(`fatal-${phase}.txt`, message);
      log(`PHASE_ERROR ${phase}: ${message.split("\n")[0]}`);
      // The browser survived? keep going, otherwise restart it once.
      try {
        await snap();
      } catch {
        log("  devtools dead -> restarting chrome");
        await login().catch(() => {});
        await armPrintStub().catch(() => {});
        try { await chrome?.stop?.(); } catch {}
        await sleep(600);
        try {
          await startChrome();
          await login();
        } catch (restartError) {
          log(`  restart failed: ${restartError}`);
          break;
        }
      }
    }
  }
  store("summary.json", summary);
  await stopAll();
  log(`done -> ${OUT}`);
  /* Harness fix (stage40): a phase that threw was recorded in summary.json but the process still
     exited 0, so the driver logged "exit=0" for a run that produced no measurement. A failed phase
     has to be visible to the caller, otherwise the deliverable builders read the carried artifact as
     if the re-run had succeeded. */
  const failed = (summary.ran ?? []).filter((r) => r.status !== "ok");
  if (failed.length) {
    log(`FAILED_PHASES: ${failed.map((f) => `${f.phase}(${String(f.error ?? "").slice(0, 90)})`).join(", ")}`);
    process.exitCode = 1;
  }
}

main().catch(async (error) => {
  store("fatal.txt", String(error?.stack ?? error));
  log(`FATAL ${error?.message ?? error}`);
  await stopAll();
  process.exitCode = 1;
});
