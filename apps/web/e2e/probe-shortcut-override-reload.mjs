#!/usr/bin/env node
/**
 * Diagnostic probe for the activity-shortcuts-v26 scenario-05 failure
 * "WAIT_TIMEOUT: about dialog from the new chord".
 *
 * The spec rebinds shortcut.about to Ctrl+Alt+K, sees the new chord in the
 * catalogue, reloads, presses the chord and waits for the About dialog. This
 * probe reproduces that path and dumps the runtime state around the press so
 * the failure can be attributed to either the product (overrides not applied
 * after reload / chord swallowed) or the test (wrong focus, dialog open, wrong
 * storage key).
 *
 * Usage: CUBI_PREVIEW_URL=http://127.0.0.1:4700 node e2e/probe-shortcut-override-reload.mjs
 */
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, pinWorkspaceLanguage } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4700";
const PROJECT = "preview-rps-01";
const PREFIX = "cubi:workspace-shortcut-overrides";
const CTRL = 2;
const ALT = 1;
const out = [];
const say = (line) => { out.push(line); process.stdout.write(`${line}\n`); };

async function press(page, key, code, keyCode, modifiers = 0) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers });
  await sleep(70);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers });
  await sleep(500);
}

async function snapshot(page, tag) {
  return page.evaluate(`(() => {
    const active = document.activeElement;
    const shell = document.querySelector("[data-desktop-shell]");
    const rows = [...document.querySelectorAll('[data-desktop-dialog="shortcuts"][open] [data-shortcut-row]')]
      .filter((row) => row.dataset.shortcutId === "shortcut.about")
      .map((row) => row.textContent.replace(/\\s+/g, " ").trim().slice(0, 90));
    return {
      tag: ${JSON.stringify(tag)},
      path: location.pathname + location.search,
      shell: Boolean(shell),
      focus: active ? active.tagName + (active.dataset ? " " + JSON.stringify(active.dataset) : "") : null,
      openDialogs: [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset?.desktopDialog ?? d.id ?? "?"),
      aboutRow: rows[0] ?? null,
      storedKeys: Object.keys(localStorage).filter((k) => k.startsWith("${PREFIX}")),
      stored: Object.fromEntries(Object.keys(localStorage).filter((k) => k.startsWith("${PREFIX}")).map((k) => [k, localStorage.getItem(k)])),
      aboutOpen: Boolean(document.querySelector('[data-desktop-dialog="about"][open]')),
    };
  })()`);
}

async function main() {
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  say(`health ${JSON.stringify(health)}`);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  try {
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fproject%3D${PROJECT}%26view%3Dlive`, null, "login");
    await page.evaluate(`(() => { document.querySelector('button[name="role"][value="planner"]')?.click(); return true; })()`);
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project card");
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "rows");
    await pinWorkspaceLanguage(page, "en");
    await sleep(400);

    say(`session ${JSON.stringify(await page.evaluate(`(() => ({
      role: document.querySelector("[data-session-role]")?.textContent?.trim() ?? null,
      userId: document.querySelector("[data-desktop-shell]")?.dataset?.workspaceUser ?? null,
      shellAttrs: Object.keys(document.querySelector("[data-desktop-shell]")?.dataset ?? {}),
    }))()`))}`);

    // Rebind through the product UI, exactly as the spec does.
    await page.click('[data-toolbar-command="toolbar.help"]');
    await sleep(400);
    say(`after F1 ${JSON.stringify(await snapshot(page, "after-f1"))}`);
    await page.evaluate(`(() => { document.querySelector('[data-desktop-dialog="shortcuts"][open] [data-shortcut-change="shortcut.about"]')?.click(); return true; })()`);
    await sleep(300);
    await press(page, "k", "KeyK", 75, CTRL | ALT);
    await sleep(700);
    say(`after capture ${JSON.stringify(await snapshot(page, "after-capture"))}`);
    await page.evaluate(`(() => { document.querySelector('[data-desktop-dialog="shortcuts"][open] form button')?.close?.(); document.querySelector('[data-desktop-dialog="shortcuts"][open]')?.close(); return true; })()`);
    await sleep(300);

    await page.navigate(`${baseUrl}/app?view=live&project=${PROJECT}`, "#cp-activity-grid tbody tr[data-activity-id]", "reload");
    await sleep(1200);
    say(`after reload ${JSON.stringify(await snapshot(page, "after-reload"))}`);

    /* Variant A: press the rebound chord WITHOUT opening the shortcuts dialog first.
       If this fails while the post-render attempt succeeds, the cold-start catalogue
       is not hydrated with the stored overrides (product defect). */
    await page.evaluate(`(() => {
      const el = document.querySelector("[data-desktop-shell]");
      const target = [...(el?.querySelectorAll("[data-desktop-command], [data-desktop-menu]") ?? [])].find((i) => i.getClientRects().length > 0 && !i.disabled);
      target?.focus();
      return target ? target.dataset.desktopCommand ?? "focused" : "none";
    })()`);
    await sleep(200);
    await press(page, "k", "KeyK", 75, CTRL | ALT);
    await sleep(900);
    say(`cold-start chord ${JSON.stringify(await snapshot(page, "cold-start-chord"))}`);
    await page.evaluate(`(() => { document.querySelector('[data-desktop-dialog="about"][open]')?.close(); return true; })()`);
    await sleep(300);

    // Does the catalogue show the override after reload?
    await page.click('[data-toolbar-command="toolbar.help"]');
    await sleep(500);
    say(`catalogue after reload ${JSON.stringify(await snapshot(page, "reload-catalogue"))}`);
    await page.evaluate(`(() => { document.querySelector('[data-desktop-dialog="shortcuts"][open]')?.close(); return true; })()`);
    await sleep(400);

    // Press the rebound chord with nothing open.
    const shell = await page.evaluate(`(() => {
      const el = document.querySelector("[data-desktop-shell]");
      const target = [...(el?.querySelectorAll("[data-desktop-command], [data-desktop-menu]") ?? [])].find((i) => i.getClientRects().length > 0 && !i.disabled);
      target?.focus();
      return target ? (target.dataset.desktopCommand ?? target.dataset.desktopMenu ?? "focused") : "none";
    })()`);
    say(`focus target ${shell}`);
    await press(page, "k", "KeyK", 75, CTRL | ALT);
    await sleep(900);
    say(`after rebound chord ${JSON.stringify(await snapshot(page, "after-chord"))}`);

    // Control: a default chord still works after reload.
    await page.click('[data-toolbar-command="toolbar.help"]');
    await sleep(500);
    say(`the Help toolbar entry still opens the catalogue ${JSON.stringify(await snapshot(page, "f1-control"))}`);
  } catch (error) {
    say(`PROBE_ERROR ${error && error.message ? error.message : error}`);
  } finally {
    try { page?.cdp?.close(); chrome?.cdp?.close(); await chrome?.stop?.(); } catch { /* best effort */ }
    writeProbeReport(out);
  }
}

function writeProbeReport(lines) {
  try {
    const { writeFileSync } = require("node:fs");
    writeFileSync(join(artifactsDir, "probe-shortcut-override-reload.txt"), `${lines.join("\n")}\n`, "utf8");
  } catch {
    // ESM context: the console output is the artifact.
  }
}

main().catch((error) => {
  process.stderr.write(`${error?.stack ?? error}\n`);
  process.exitCode = 1;
});
