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
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, startManagedRuntime, gitHead, artifactsDir } from "./repo/apps/web/e2e/preview-e2e.mjs";

const PHASES = (process.env.PHASES || "search,keys,en").split(",").map((s) => s.trim()).filter(Boolean);
const PROJECT = "preview-rps-01";
const OUT = join(artifactsDir, "stage23b");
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

function helpRows() {
  const file = join(process.cwd(), "help-key-register.tsv");
  if (!existsSync(file)) throw new Error(`HELP_REGISTER_MISSING: ${file}`);
  const [header, ...lines] = readFileSync(file, "utf8").split(/\r?\n/).filter(Boolean);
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
let baseUrl = "";

async function startRuntime() {
  log("starting isolated preview runtime (fresh SQLite, own port) ...");
  runtime = await startManagedRuntime({ reset: true });
  baseUrl = runtime.baseUrl;
  store("runtime.json", { baseUrl, gitHead: gitHead(), mode: "LOCAL_RUNTIME", reset: true, startedAt: new Date().toISOString() });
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
  page.cdp.on("Runtime.exceptionThrown", (p) => {
    store("fatal.txt", `PAGE_EXCEPTION ${p.exceptionDetails?.exception?.description ?? p.exceptionDetails?.text}`);
  });
}

async function login() {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  await sleep(700);
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((r) => r.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "personas after logout");
  }
  const clicked = await page.evaluate(`(() => {
    const b = [...document.querySelectorAll("form button")].find((x) => (x.textContent || "").trim().startsWith("Planner"));
    if (!b) return false;
    b.click();
    return true;
  })()`);
  if (!clicked) throw new Error("PLANNER_BUTTON_MISSING");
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
      dialogs: [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset.desktopDialog ?? "dialog"),
      popups: [...document.querySelectorAll("[data-desktop-popup],[data-desktop-submenu-popup]")].filter((p) => !p.hidden).map((p) => p.dataset.desktopPopup ?? p.dataset.desktopSubmenuPopup),
      visibleRows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]:not([hidden])").length,
      notice: (document.querySelector(".cp-notice, [data-desktop-notice], .cp-status-line")?.textContent || "").trim().slice(0, 90),
      dirty: (document.querySelector("[data-unsaved], .is-dirty")?.textContent || "").trim().slice(0, 60)
    });
  })()`);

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

async function probeCombo(combo, context) {
  apiWrites = [];
  await focusShell();
  const before = await snap();
  await pressCombo(combo);
  const after = await snap();
  const changed = [];
  for (const k of Object.keys(after)) {
    if (JSON.stringify(before[k]) !== JSON.stringify(after[k])) changed.push(`${k}: ${JSON.stringify(before[k])} -> ${JSON.stringify(after[k])}`);
  }
  const effect = after.dialogs.length > before.dialogs.length ? "DIALOG_OPENED"
    : after.popups.length > before.popups.length ? "POPUP_OPENED"
    : apiWrites.length > 0 ? "API_WRITE"
    : changed.length > 0 ? "STATE_CHANGED"
    : "NO_EFFECT";
  const result = { label: combo.label, key: combo.key, code: combo.code, modifiers: combo.modifiers, context, effect, changes: changed, api_writes: [...apiWrites] };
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
  const previous = loadExisting("key-probes.json");
  const out = Array.isArray(previous) ? previous : [];
  const done = new Set(out.filter((e) => !e.skipped).map((e) => e.row));
  for (const row of DIRECT) {
    if (done.has(row.row_id)) continue;
    const combo = normalizeCombo(row.sequence);
    if (!combo.windowsVirtualKeyCode && combo.key.length > 1) {
      out.push({ row: row.row_id, sequence: row.sequence, command: row.command, skipped: `UNMAPPED_KEYCODE ${combo.key}` });
      continue;
    }
    const r = await probeCombo(combo, "grid focus / shell focus");
    out.push({ row: row.row_id, pdf_page: row.pdf_page, printed_page: row.printed_page, menu: row.menu, sequence: row.sequence, help_command: row.command, ...r });
    log(`  ${row.row_id} ${row.sequence} (${row.command}) -> ${r.effect}${r.api_writes.length ? " " + r.api_writes.join(",") : ""}`);
    store("key-probes.json", out);
  }
  store("key-probes.json", out);
  if (out.length >= DIRECT.length) store("keys-DONE.json", { rows: out.length, at: new Date().toISOString() });
  log(`  key probes recorded: ${out.length}/${DIRECT.length}`);
  return out;
}

/* ----------------------------------------------------------- Stage 2: cascades */

async function cascadeProbe(menuLetter, itemLetter) {
  apiWrites = [];
  await focusShell();
  const before = await snap();
  // Order A: hold Alt for the menu letter, release, then press the item letter.
  await press(menuLetter, `Key${menuLetter.toUpperCase()}`, LETTER[menuLetter], ALT, 500);
  const afterMenu = await snap();
  await press(itemLetter, `Key${itemLetter.toUpperCase()}`, LETTER[itemLetter], 0, 600);
  const afterPlain = await snap();
  // Order B: the P6 literal reading (Alt held for both letters).
  await closeEverything();
  await focusShell();
  await press(menuLetter, `Key${menuLetter.toUpperCase()}`, LETTER[menuLetter], ALT, 450);
  await press(itemLetter, `Key${itemLetter.toUpperCase()}`, LETTER[itemLetter], ALT, 600);
  const afterAltBoth = await snap();
  await closeEverything();
  const menuOpened = afterMenu.popups.length > 0 || afterMenu.dialogs.length > 0 || afterMenu.focus !== before.focus;
  const executedPlain = afterPlain.dialogs.length > before.dialogs.length || apiWrites.length > 0;
  const executedAlt = afterAltBoth.dialogs.length > before.dialogs.length;
  return {
    sequence: `Alt-${menuLetter.toUpperCase()}, ${itemLetter.toUpperCase()}`,
    menu_opened_by_first_key: menuOpened,
    menu_open_state: { popups: afterMenu.popups, focus: afterMenu.focus },
    second_key_order_A: { focus: afterPlain.focus, dialogs: afterPlain.dialogs, api_writes: [...apiWrites] },
    second_key_order_B_alt_held: { focus: afterAltBoth.focus, dialogs: afterAltBoth.dialogs },
    command_executed: executedPlain || executedAlt,
    verdict: executedPlain || executedAlt ? "EXECUTED" : menuOpened ? "MENU_ONLY_NO_EXECUTION" : "NO_EFFECT",
  };
}

async function runEnPhase() {
  const out = loadExisting("en-cascades.json") ?? { menu_model: null, cascades: [], cascades_by_letter: [], items: [] };
  out.items = out.items ?? [];
  const doneCascades = new Set(out.cascades.map((c) => c.sequence));
  const doneLetters = new Set(out.cascades_by_letter.map((c) => c.row));
  const doneMenus = new Set(out.items.map((i) => i.menu));

  // Menu model: open every top-level menu and read item labels + declared accelerators.
  if (!out.menu_model) out.menu_model = JSON.parse(await page.evaluate(`(() => {
    const menus = [...document.querySelectorAll("[data-desktop-menu]")].map((m) => ({
      id: m.dataset.desktopMenu,
      accesskey: m.accessKey || null,
      label: (m.textContent || "").trim().slice(0, 30),
      disabled: Boolean(m.disabled),
      title: m.title || null
    }));
    return JSON.stringify(menus);
  })()`));
  log(`  top-level menus: ${out.menu_model.map((m) => `${m.id}(${m.accesskey ?? "-"})`).join(" ")}`);

  // Full item dump (needs the popup built in the DOM; open each menu programmatically).
  out.items = [];
  for (const menu of out.menu_model) {
    if (doneMenus.has(menu.id)) continue;
    await page.evaluate(`(() => { document.querySelector('[data-desktop-menu="${menu.id}"]')?.click(); return true; })()`);
    await sleep(320);
    const items = JSON.parse(await page.evaluate(`(() => {
      const p = document.querySelector('[data-desktop-popup="${menu.id}"]');
      if (!p) return "[]";
      return JSON.stringify([...p.querySelectorAll("[data-desktop-command],[role=\\"menuitem\\"]")].map((i) => ({
        label: (i.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 60),
        command: i.dataset.desktopCommand ?? null,
        shortcut: i.querySelector("kbd")?.textContent?.trim() ?? null,
        disabled: Boolean(i.disabled) || i.getAttribute("aria-disabled") === "true",
        submenu: Boolean(i.dataset.desktopSubmenu ?? i.querySelector("[data-desktop-submenu-popup],[aria-haspopup]"))
      })));
    })()`));
    out.items.push({ menu: menu.id, accesskey: menu.accesskey, count: items.length, items });
    doneMenus.add(menu.id);
    await closeEverything();
    store("en-cascades.json", out);
  }
  const total = out.items.reduce((n, m) => n + m.count, 0);
  log(`  menu items read: ${total} across ${out.items.length} menus`);

  // Mandated cascades from the directive + the rest of the register's Alt letters.
  const mandated = [["t", "s", "K132/Alt-T, S = Schedule"], ["t", "l", "Alt-T, L = Level Resources"], ["f", "s", "Alt-F, S"], ["e", "l", "Alt-E, L"], ["v", "r", "Alt-V, R"]];
  for (const [m, i, why] of mandated) {
    if (doneCascades.has(`Alt-${m.toUpperCase()}, ${i.toUpperCase()}`)) continue;
    const r = await cascadeProbe(m, i);
    r.help_reference = why;
    out.cascades.push(r);
    log(`  cascade ${r.sequence} (${why}) -> ${r.verdict}`);
    store("en-cascades.json", out);
  }

  // One cascade per documented Alt menu letter (first documented item of that menu).
  for (const letter of MENU_LETTERS) {
    const rows = HOT.filter((r) => new RegExp(`Alt-${letter.toUpperCase()}`, "i").test(r.sequence) && /[A-Za-z]$/.test(r.sequence));
    if (!rows.length) continue;
    const picked = rows.slice(0, 2);
    for (const row of picked) {
      if (doneLetters.has(row.row_id)) continue;
      const second = (row.sequence.match(/,\s*([A-Za-z])\s*$/) ?? [, letter])[1].toLowerCase();
      const r = await cascadeProbe(letter, second);
      r.row = row.row_id;
      r.pdf_page = row.pdf_page;
      r.printed_page = row.printed_page;
      r.menu = row.menu;
      r.help_command = row.command;
      r.help_sequence = row.sequence;
      out.cascades_by_letter.push(r);
      log(`  ${row.row_id} ${row.sequence} (${row.command}) -> ${r.verdict}`);
      store("en-cascades.json", out);
    }
  }
  store("en-cascades.json", out);
  const expectedMandated = mandated.length;
  const letterRows = MENU_LETTERS.reduce((n, l) => n + Math.min(2, HOT.filter((r) => new RegExp(`Alt-${l.toUpperCase()}`, "i").test(r.sequence) && /[A-Za-z]$/.test(r.sequence)).length), 0);
  if (out.cascades.length >= expectedMandated && out.cascades_by_letter.length >= letterRows && out.items.length >= (out.menu_model?.length ?? 99)) {
    store("en-DONE.json", { items: out.items.length, cascades: out.cascades.length, letter_cascades: out.cascades_by_letter.length, at: new Date().toISOString() });
  }
  log(`  en phase: menus ${out.items.length}/${out.menu_model?.length ?? "?"}, mandated cascades ${out.cascades.length}, letter cascades ${out.cascades_by_letter.length}`);
  return out;
}

/* ----------------------------------------------------------------------- main */

async function main() {
  await startRuntime();
  await startChrome();
  await login();
  const initial = await snap();
  log(`  booted: locale=${initial.lang}/${initial.dir} rows=${initial.visibleRows}`);
  store("boot-state.json", initial);

  const summary = { baseUrl, initial, ran: [] };
  for (const phase of PHASES) {
    log(`--- phase ${phase} ---`);
    try {
      if (phase === "search") await runPass();
      else if (phase === "keys") await runKeysPhase();
      else if (phase === "en") await runEnPhase();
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
}

main().catch(async (error) => {
  store("fatal.txt", String(error?.stack ?? error));
  log(`FATAL ${error?.message ?? error}`);
  await stopAll();
  process.exitCode = 1;
});
