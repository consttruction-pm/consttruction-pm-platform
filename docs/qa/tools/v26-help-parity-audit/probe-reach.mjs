#!/usr/bin/env node
/**
 * Keyboard "reach" probe: does the page even see the documented key, and does
 * the CUBI shell claim it (preventDefault) before the browser acts?
 *
 * This separates three things the raw key probes cannot:
 *   BROWSER_OWNS_KEY  - no keydown reached the document at all
 *   SEEN_NOT_HANDLED  - the page saw it, nothing prevented it, nothing happened
 *   CUBI_HANDLES      - the shell preventDefaults and a visible effect follows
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
const ALT = 1;
const SHIFT = 8;
const OUT = join(artifactsDir, "reach");
mkdirSync(OUT, { recursive: true });

const log = (m) => process.stdout.write(`${m}${NL}`);
const store = (name, value) => writeFileSync(join(OUT, name), `${JSON.stringify(value, null, 2)}${NL}`);

const FUN = { F1: 112, F2: 113, F3: 114, F4: 115, F5: 116, F7: 118, F9: 120, F10: 121, F12: 123, Insert: 45, Delete: 46, Escape: 27 };
const LETTER = { a: 65, b: 66, c: 67, d: 68, e: 69, f: 70, g: 71, h: 72, i: 73, l: 76, n: 78, o: 79, p: 80, r: 82, s: 83, t: 84, v: 86, w: 87, x: 88, z: 90 };

const COMBOS = [
  ["K115", "Ctrl+N", "New", { key: "n", code: "KeyN", keyCode: 78, modifiers: CTRL }],
  ["K116", "Ctrl+O", "Open", { key: "o", code: "KeyO", keyCode: 79, modifiers: CTRL }],
  ["K117", "Ctrl+W", "Close All", { key: "w", code: "KeyW", keyCode: 87, modifiers: CTRL }],
  ["K118", "Ctrl+P", "Print", { key: "p", code: "KeyP", keyCode: 80, modifiers: CTRL }],
  ["K119", "F10", "Commit Changes", { key: "F10", code: "F10", keyCode: 121, modifiers: 0 }],
  ["K120", "F5", "Refresh Data", { key: "F5", code: "F5", keyCode: 116, modifiers: 0 }],
  ["K121", "Ctrl+Z", "Undo", { key: "z", code: "KeyZ", keyCode: 90, modifiers: CTRL }],
  ["K122", "Ctrl+X", "Cut", { key: "x", code: "KeyX", keyCode: 88, modifiers: CTRL }],
  ["K123", "Ctrl+C", "Copy", { key: "c", code: "KeyC", keyCode: 67, modifiers: CTRL }],
  ["K124", "Ctrl+V", "Paste", { key: "v", code: "KeyV", keyCode: 86, modifiers: CTRL }],
  ["K125", "Insert", "Add", { key: "Insert", code: "Insert", keyCode: 45, modifiers: 0 }],
  ["K126", "Delete", "Delete", { key: "Delete", code: "Delete", keyCode: 46, modifiers: 0 }],
  ["K127", "Ctrl+F", "Find", { key: "f", code: "KeyF", keyCode: 70, modifiers: CTRL }],
  ["K128", "F3", "Find Next", { key: "F3", code: "F3", keyCode: 114, modifiers: 0 }],
  ["K129", "Ctrl+R", "Replace", { key: "r", code: "KeyR", keyCode: 82, modifiers: CTRL }],
  ["K130", "F7", "Spell Check", { key: "F7", code: "F7", keyCode: 118, modifiers: 0 }],
  ["K131", "Alt+F1", "Hint Help", { key: "F1", code: "F1", keyCode: 112, modifiers: ALT }],
  ["K132", "F9", "Schedule", { key: "F9", code: "F9", keyCode: 120, modifiers: 0 }],
  ["K133", "Shift+F9", "Level Resources", { key: "F9", code: "F9", keyCode: 120, modifiers: SHIFT }],
  ["K134", "Shift+F12", "Disable Auto-Reorganization", { key: "F12", code: "F12", keyCode: 123, modifiers: SHIFT }],
  ["K135", "Ctrl+F1", "Local Help", { key: "F1", code: "F1", keyCode: 112, modifiers: CTRL }],
  ["K136", "Ctrl+Alt+F1", "Online Help", { key: "F1", code: "F1", keyCode: 112, modifiers: CTRL | ALT }],
];

const CASCADING = [
  ["K085", "Alt-T, S", "Schedule", "t", "s"],
  ["K086", "Alt-T, L", "Level Resources", "t", "l"],
  ["K001", "Alt-F, N", "New", "f", "n"],
  ["K040", "Alt-V, O", "Layout", "v", "o"],
  ["K068", "Alt-N, P", "Projects", "n", "p"],
  ["K106", "Alt-A, U", "Users", "a", "u"],
];

const runtime = await startManagedRuntime({ reset: true });
const baseUrl = runtime.baseUrl;
store("runtime.json", { baseUrl, gitHead: gitHead(), mode: "LOCAL_RUNTIME", reset: true });
log(`runtime ${baseUrl}`);

const chrome = await launchChrome();
const page = new Page(chrome.cdp);
await page.initialize();
await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

let apiWrites = [];
page.cdp.on("Network.requestWillBeSent", (p) => {
  if (p.request.method !== "GET" && p.request.method !== "OPTIONS" && p.request.url.includes("/api/")) apiWrites.push(`${p.request.method} ${p.request.url.replace(baseUrl, "")}`);
});

async function press(key, code, keyCode, modifiers = 0, settle = 420) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers });
  await sleep(70);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers });
  await sleep(settle);
}

const snapshotState = () =>
  page.evaluate(`(() => {
    const a = document.activeElement;
    return JSON.stringify({
      focus: a ? a.tagName + "|" + (a.dataset.desktopCommand ?? a.dataset.desktopMenu ?? a.id ?? "") : null,
      dialogs: [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset.desktopDialog ?? "dialog"),
      popups: [...document.querySelectorAll("[data-desktop-popup],[data-desktop-submenu-popup]")].filter((p) => !p.hidden).length
    });
  })()`);

/* install the reach instrument after login */
await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
await sleep(700);
await page.evaluate(`(() => { const b = [...document.querySelectorAll("form button")].find((x) => (x.textContent || "").trim().startsWith("Planner")); if (b) b.click(); return true; })()`);
await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "projects", 30000);
await page.click(`[data-project-id="${PROJECT}"]`);
await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "rows", 30000);
await sleep(1200);

await page.evaluate(`(() => {
  window.__reach = { capture: [], bubble: [] };
  document.addEventListener("keydown", (e) => {
    window.__reach.capture.push([e.key, e.code, e.ctrlKey ? 1 : 0, e.altKey ? 1 : 0, e.shiftKey ? 1 : 0]);
  }, true);
  window.addEventListener("keydown", (e) => {
    window.__reach.bubble.push([e.key, e.code, e.ctrlKey ? 1 : 0, e.altKey ? 1 : 0, e.shiftKey ? 1 : 0, e.defaultPrevented ? 1 : 0]);
  }, false);
  return true;
})()`);

async function resetReach() {
  await page.evaluate(`(() => { window.__reach = { capture: [], bubble: [] }; return true; })()`);
}
async function readReach() {
  return JSON.parse(await page.evaluate(`JSON.stringify(window.__reach ?? { capture: [], bubble: [] })`));
}
async function focusShell() {
  await page.evaluate(`(() => {
    const shell = document.querySelector("[data-desktop-shell]");
    const b = [...(shell ? shell.querySelectorAll("[data-desktop-command],[data-desktop-menu]") : [])].find((i) => i.getClientRects().length > 0 && !i.disabled);
    if (b) b.focus();
    return true;
  })()`);
  await sleep(120);
}
async function closeAll() {
  await press("Escape", "Escape", 27, 0, 200);
  await press("Escape", "Escape", 27, 0, 200);
}

const results = [];
for (const [row, seq, cmd, c] of COMBOS) {
  apiWrites = [];
  await closeAll();
  await focusShell();
  await resetReach();
  const before = JSON.parse(await snapshotState());
  await press(c.key, c.code, c.keyCode, c.modifiers, 600);
  const reach = await readReach();
  const after = JSON.parse(await snapshotState());
  const seen = reach.capture.length > 0;
  const prevented = reach.bubble.some((e) => e[5] === 1);
  const effect = after.dialogs.length > before.dialogs.length ? "DIALOG_OPENED"
    : after.popups > before.popups ? "POPUP_OPENED"
    : apiWrites.length ? "API_WRITE"
    : after.focus !== before.focus ? "FOCUS_MOVED"
    : "NO_VISIBLE_EFFECT";
  const verdict = !seen ? "BROWSER_OWNS_KEY" : prevented ? "CUBI_HANDLES" : effect === "NO_VISIBLE_EFFECT" ? "SEEN_NOT_HANDLED" : "SEEN_HANDLED_IMPLICITLY";
  results.push({ row, sequence: seq, help_command: cmd, page_saw_keydown: seen, shell_prevented_default: prevented, effect, api_writes: [...apiWrites], events: reach.capture.length, focus: `${before.focus} -> ${after.focus}` });
  log(`  ${row} ${seq.padEnd(12)} ${cmd.slice(0, 26).padEnd(26)} seen=${seen} prevented=${prevented} ${effect} -> ${verdict}`);
  store("reach.json", { baseUrl, results });
}

const cascades = [];
for (const [row, seq, cmd, m, i] of CASCADING) {
  apiWrites = [];
  await closeAll();
  await focusShell();
  await resetReach();
  await press(m, `Key${m.toUpperCase()}`, LETTER[m], ALT, 500);
  const afterFirst = await readReach();
  await press(i, `Key${i.toUpperCase()}`, LETTER[i], 0, 700);
  const afterSecond = await readReach();
  const state = JSON.parse(await page.evaluate(`(() => { const a=document.activeElement; return JSON.stringify({focus:a?a.tagName+"|"+(a.dataset.desktopCommand ?? a.dataset.desktopMenu ?? a.id ?? "")+"|"+((a.textContent||"").trim().slice(0,40)):null,dialogs:[...document.querySelectorAll("dialog[open]")].map(d=>d.dataset.desktopDialog),popups:[...document.querySelectorAll("[data-desktop-popup],[data-desktop-submenu-popup]")].filter(p=>!p.hidden).map(p=>p.dataset.desktopPopup)}); })()`));
  cascades.push({ row, sequence: seq, help_command: cmd, alt_menu_seen_by_page: afterFirst.capture.length > 0, item_letter_seen_by_page: afterSecond.capture.length > 0, prevented_on_item_letter: afterSecond.bubble.some((e) => e[5] === 1), state_after_cascade: state, api_writes: [...apiWrites] });
  log(`  ${row} ${seq}: menu_key_seen=${afterFirst.capture.length} item_key_seen=${afterSecond.capture.length} prevented=${cascades.at(-1).prevented_on_item_letter} focus=${state.focus}`);
  store("reach-cascades.json", { baseUrl, cascades });
}
store("reach-cascades.json", { baseUrl, cascades });
log(`written to ${OUT}`);
try { await chrome.stop(); } catch {}
try { await runtime.stop(); } catch {}
process.exit(0);
