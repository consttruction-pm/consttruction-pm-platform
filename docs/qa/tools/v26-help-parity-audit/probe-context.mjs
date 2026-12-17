#!/usr/bin/env node
/**
 * Context-controlled keyboard probe: repeats the keys whose earlier "no effect"
 * verdict may have been caused by a missing precondition (no row selected, no
 * unsaved change) instead of an unbound command, and records the reason text the
 * shortcut catalogue itself reports for each of them.
 *
 * Evidence label: LOCAL_RUNTIME (own managed runtime, fresh --reset SQLite).
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, startManagedRuntime, gitHead, artifactsDir } from "./repo/apps/web/e2e/preview-e2e.mjs";

const NL = String.fromCharCode(10);
const PROJECT = "preview-rps-01";
const CTRL = 2;
const OUT = join(artifactsDir, "context");
mkdirSync(OUT, { recursive: true });
const log = (m) => process.stdout.write(`${m}${NL}`);
const store = (name, v) => writeFileSync(join(OUT, name), `${JSON.stringify(v, null, 2)}${NL}`);

const DIALOG_SEL = '[data-desktop-dialog="shortcuts"][open]';

const runtime = await startManagedRuntime({ reset: true });
const baseUrl = runtime.baseUrl;
store("runtime.json", { baseUrl, gitHead: gitHead(), mode: "LOCAL_RUNTIME", reset: true });
log(`runtime ${baseUrl}`);

const chrome = await launchChrome();
const page = new Page(chrome.cdp);
await page.initialize();
await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
let apiWrites = [];
let nativeDialogs = [];
page.cdp.on("Page.javascriptDialogOpening", async (p) => {
  nativeDialogs.push({ type: p.type, message: (p.message || "").slice(0, 160) });
  log(`  NATIVE_DIALOG ${p.type}: ${(p.message || "").slice(0, 90)}`);
  try { await page.cdp.send("Page.handleJavaScriptDialog", { accept: false }); } catch {}
});
page.cdp.on("Network.requestWillBeSent", (p) => {
  if (p.request.method !== "GET" && p.request.method !== "OPTIONS" && p.request.url.includes("/api/")) apiWrites.push(`${p.request.method} ${p.request.url.replace(baseUrl, "")}`);
});

async function press(key, code, keyCode, modifiers = 0, settle = 700) {
  try {
    await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers });
    await sleep(70);
    await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers });
  } catch (error) {
    nativeDialogs.push({ blocked: true, error: String(error?.message ?? error).slice(0, 120), key });
    log(`  DISPATCH_BLOCKED ${key}: ${String(error?.message ?? error).slice(0, 80)}`);
  }
  await sleep(settle);
}

const state = async () =>
  JSON.parse(await page.evaluate(`(() => {
    const a = document.activeElement;
    const sel = [...document.querySelectorAll('#cp-activity-grid tbody tr[aria-selected="true"], #cp-activity-grid tbody tr.is-selected, #cp-activity-grid tbody tr[data-selected="true"]')].length;
    return JSON.stringify({
      focus: a ? a.tagName + "|" + (a.dataset.desktopCommand ?? a.dataset.desktopMenu ?? a.dataset.activityId ?? a.id ?? "") + "|" + ((a.textContent || "").trim().slice(0, 40)) : null,
      dialogs: [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset.desktopDialog ?? "dialog"),
      popups: [...document.querySelectorAll("[data-desktop-popup],[data-desktop-submenu-popup]")].filter((p) => !p.hidden).map((p) => p.dataset.desktopPopup ?? p.dataset.desktopSubmenuPopup),
      rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]:not([hidden])").length,
      selected: sel,
      notice: (document.querySelector(".cp-notice, [data-desktop-notice], .cp-status-line")?.textContent || "").trim().slice(0, 100)
    });
  })()`));

await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
await sleep(700);
await page.evaluate(`(() => { const b = [...document.querySelectorAll("form button")].find((x) => (x.textContent || "").trim().startsWith("Planner")); if (b) b.click(); return true; })()`);
await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "projects", 30000);
await page.click(`[data-project-id="${PROJECT}"]`);
await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "rows", 30000);
await sleep(1200);

await page.evaluate(`(() => {
  window.__reach = { capture: [], bubble: [] };
  document.addEventListener("keydown", (e) => { window.__reach.capture.push([e.key, e.code]); }, true);
  window.addEventListener("keydown", (e) => { window.__reach.bubble.push([e.key, e.code, e.defaultPrevented ? 1 : 0]); }, false);
  return true;
})()`);

async function resetReach() { await page.evaluate(`(() => { window.__reach = { capture: [], bubble: [] }; return true; })()`); }
async function reach() { return JSON.parse(await page.evaluate(`JSON.stringify(window.__reach ?? { capture: [], bubble: [] })`)); }

/* 1. what the catalogue itself declares about these keys (reason strings) */
await focusShellLike();
async function focusShellLike() {
  await page.evaluate(`(() => { const b = document.querySelector("[data-desktop-menu]"); if (b) b.focus(); return true; })()`);
  await sleep(150);
}
await press("F1", "F1", 112, 0, 800);
const dialogOpen = await page.evaluate(`Boolean(document.querySelector(${JSON.stringify(DIALOG_SEL)}))`);
let declared = [];
if (dialogOpen) {
  declared = JSON.parse(await page.evaluate(`(() => {
    const d = document.querySelector(${JSON.stringify(DIALOG_SEL)});
    return JSON.stringify([...d.querySelectorAll("[data-shortcut-row]")].map((r) => ({
      id: r.dataset.shortcutId, keys: (r.querySelector("kbd")?.textContent || "").trim(),
      label: (r.querySelector("td")?.textContent || "").trim().slice(0, 60),
      unavailable: r.classList.contains("is-unavailable"),
      reason: (r.querySelector(".cp-shortcut-reason")?.textContent || "").trim().slice(0, 120)
    })));
  })()`));
  store("catalogue-declared.json", { dialog_open: dialogOpen, rows: declared });
  log(`catalogue rows: ${declared.length}, unavailable: ${declared.filter((r) => r.unavailable).length}`);
  await press("Escape", "Escape", 27, 0, 400);
} else {
  store("catalogue-declared.json", { dialog_open: false, note: "F1 did not open the shortcuts dialog on this runtime" });
  log("F1 did not open the shortcuts dialog");
}

/* 2. select one activity row, then repeat the Edit keys */
const firstRow = (await state()).rows;
await page.click("#cp-activity-grid tbody tr[data-activity-id]:not([hidden])");
await sleep(500);
const selectedState = await state();
log(`rows=${firstRow} selected_after_click=${selectedState.selected}`);

const KEYS = [
  ["K123", "Ctrl+C", "Copy", "c", "KeyC", 67, CTRL],
  ["K122", "Ctrl+X", "Cut", "x", "KeyX", 88, CTRL],
  ["K124", "Ctrl+V", "Paste", "v", "KeyV", 86, CTRL],
  ["K126", "Delete", "Delete", "Delete", "Delete", 46, 0],
  ["K128", "F3", "Find Next", "F3", "F3", 114, 0],
  ["K118", "Ctrl+P", "Print", "p", "KeyP", 80, CTRL],
  ["K130", "F7", "Spell Check", "F7", "F7", 118, 0],
  ["K129", "Ctrl+R", "Replace", "r", "KeyR", 82, CTRL],
];

const results = [];
for (const [row, seq, cmd, key, code, kc, mod] of KEYS) {
  apiWrites = [];
  await resetReach();
  const before = await state();
  await press(key, code, kc, mod);
  const r = await reach();
  const after = await state();
  const changes = Object.keys(after).filter((k) => JSON.stringify(before[k]) !== JSON.stringify(after[k])).map((k) => `${k}: ${JSON.stringify(before[k])} -> ${JSON.stringify(after[k])}`);
  results.push({ row, sequence: seq, help_command: cmd, precondition: "one activity row selected, grid focus", page_saw_keydown: r.capture.length > 0, shell_prevented_default: r.bubble.some((e) => e[2] === 1), changes, api_writes: [...apiWrites], native_dialogs: nativeDialogs.splice(0) });
  log(`  ${row} ${seq.padEnd(9)} seen=${r.capture.length > 0} prevented=${results.at(-1).shell_prevented_default} ${changes.length ? changes.join("; ").slice(0, 110) : "no change"}`);
  store("context-keys.json", { baseUrl, precondition: "single activity row selected", results });
  await press("Escape", "Escape", 27, 0, 350);
}

/* 2b. the same commands with real grid focus (a row cell focused, not the menu bar) */
const gridKeys = [
  ["K115", "Ctrl+N", "New", "n", "KeyN", 78, CTRL],
  ["K116", "Ctrl+O", "Open", "o", "KeyO", 79, CTRL],
  ["K121", "Ctrl+Z", "Undo", "z", "KeyZ", 90, CTRL],
  ["K132", "F9", "Schedule", "F9", "F9", 120, 0],
  ["K133", "Shift+F9", "Level Resources", "F9", "F9", 120, 8],
  ["K134", "Shift+F12", "Disable Auto-Reorganization", "F12", "F12", 123, 8],
];
const gridResults = [];
await page.evaluate(`(() => { const c = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]:not([hidden]) td"); if (c) c.setAttribute("tabindex", "-1"), c.focus(); return true; })()`);
await sleep(400);
for (const [row, seq, cmd, key, code, kc, mod] of gridKeys) {
  apiWrites = [];
  await resetReach();
  const before = await state();
  await press(key, code, kc, mod, 900);
  const r = await reach();
  const after = await state();
  const changes = Object.keys(after).filter((k) => JSON.stringify(before[k]) !== JSON.stringify(after[k])).map((k) => `${k}: ${JSON.stringify(before[k])} -> ${JSON.stringify(after[k])}`);
  gridResults.push({ row, sequence: seq, help_command: cmd, precondition: "activity cell focused", page_saw_keydown: r.capture.length > 0, shell_prevented_default: r.bubble.some((e) => e[2] === 1), dialogs_after: after.dialogs, changes, api_writes: [...apiWrites], native_dialogs: nativeDialogs.splice(0) });
  log(`  [grid] ${row} ${seq.padEnd(10)} seen=${r.capture.length > 0} prevented=${gridResults.at(-1).shell_prevented_default} dialogs=${after.dialogs.join(",") || "-"} ${changes.length ? changes.join("; ").slice(0, 90) : "no change"}`);
  store("context-grid-focus.json", { baseUrl, precondition: "activity grid cell focused", results: gridResults });
  await press("Escape", "Escape", 27, 0, 350);
}
store("context-grid-focus.json", { baseUrl, precondition: "activity grid cell focused", results: gridResults });

/* 3. F10 Commit Changes with a dirty form (unsaved change precondition) */
const dirty = [];
await page.evaluate(`(() => {
  const cell = document.querySelector('#cp-activity-grid tbody tr[data-activity-id]:not([hidden]) td [data-grid-editable], #cp-activity-grid tbody tr[data-activity-id]:not([hidden]) td input');
  if (cell) { cell.click(); return true; }
  return false;
})()`);
await sleep(600);
const dirtyState = await state();
apiWrites = [];
await resetReach();
await press("F10", "F10", 121, 0, 1200);
const r10 = await reach();
const after10 = await state();
dirty.push({
  row: "K119", sequence: "F10", help_command: "Commit Changes",
  precondition: "cell editor opened", editor_open: dirtyState.focus,
  page_saw_keydown: r10.capture.length > 0,
  shell_prevented_default: r10.bubble.some((e) => e[2] === 1),
  changes: Object.keys(after10).filter((k) => JSON.stringify(dirtyState[k]) !== JSON.stringify(after10[k])).map((k) => `${k}: ${JSON.stringify(dirtyState[k])} -> ${JSON.stringify(after10[k])}`),
  api_writes: [...apiWrites],
});
store("context-f10.json", dirty);
log(`  K119 F10 with editor open: seen=${r10.capture.length > 0} prevented=${dirty[0].shell_prevented_default} writes=${apiWrites.length}`);

await press("Escape", "Escape", 27, 0, 300);
log(`written to ${OUT}`);
try { await chrome.stop(); } catch {}
try { await runtime.stop(); } catch {}
process.exit(0);
