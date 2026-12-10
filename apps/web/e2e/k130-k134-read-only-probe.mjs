#!/usr/bin/env node
/**
 * ENG-KEY-K130 / K134 read-only probe (Help v26 F7 Spell Check, Shift+F12 Disable Auto-Reorganization).
 *
 * Both rows are recorded as BLOCKED_MISSING_SURFACE: Help documents a Spell Check command
 * (pages.txt:2251, 4853) and a switch that turns automatic WBS reorganisation off
 * (pages.txt:2263, explained at 24291-43334), and CUBI ships neither a spelling surface nor an
 * auto-reorganiser, so there is no behaviour for either chord to reach. This probe keeps that claim
 * honest by measuring the runtime instead of asserting it: the chord is dispatched to the page, the
 * shell consumes nothing, no dialog opens, no write is issued, and nothing on screen changes.
 *
 * It writes nothing, so it is safe to run against any preview at any time.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4199 node e2e/k130-k134-read-only-probe.mjs
 */

import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4199";
const PROJECT = "preview-rps-01";
const outDir = join(artifactsDir, "k130-k134-probe");
mkdirSync(outDir, { recursive: true });

const rows = [];
const writes = [];
const chord = {
  K130: { key: "F7", code: "F7", keyCode: 118, modifiers: 0, label: "Edit > Spell Check" },
  K134: { key: "F12", code: "F12", keyCode: 123, modifiers: 8, label: "Tools > Options > Disable Auto-Reorganization" },
};

function note(message) {
  process.stdout.write(`${message}\n`);
}

async function key(page, { key: keyName, code, keyCode, modifiers }) {
  const base = { key: keyName, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers };
  await page.cdp.send("Input.dispatchKeyEvent", { type: modifiers ? "rawKeyDown" : "keyDown", ...base });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
  await sleep(600);
}

async function snapshot(page) {
  return page.evaluate(`(() => {
    const active = document.activeElement;
    return {
      dialogs: document.querySelectorAll("dialog[open]").length,
      dialogsAll: document.querySelectorAll("dialog").length,
      bodyChars: (document.body.innerText || "").length,
      activeTag: active ? active.tagName.toLowerCase() : null,
      activeSpellcheck: active && "spellcheck" in active ? String(active.spellcheck) : "n/a",
      activeName: active ? (active.name || active.dataset.desktopCommand || active.id || "") : "",
      rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
    };
  })()`);
}

async function login(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  if (!(await page.evaluate('Boolean(document.querySelector(".persona"))'))) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "personas after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  if (!clicked) throw new Error("Planner login button is missing");
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(900);
}

async function main() {
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Network.requestWillBeSent", (params) => {
    if (params.request?.method && params.request.method !== "GET") writes.push({ url: params.request.url, method: params.request.method });
  });
  try {
    await page.navigate(`${baseUrl}/app?view=live`, null, "first load");
    await login(page);
    for (const [registerKey, spec] of Object.entries(chord)) {
      const before = await snapshot(page);
      const postedBefore = writes.length;
      await key(page, spec);
      const after = await snapshot(page);
      const unchanged = before.dialogs === after.dialogs && before.bodyChars === after.bodyChars && before.rows === after.rows;
      rows.push({
        registerKey,
        help: spec.label,
        chord: registerKey === "K134" ? "Shift+F12" : "F7",
        before,
        after,
        networkWrites: writes.slice(postedBefore),
        surfaceReached: !unchanged || after.dialogs > before.dialogs || writes.length > postedBefore,
      });
      note(`${registerKey} ${spec.chord}: dialogs ${before.dialogs}->${after.dialogs}, rows ${before.rows}->${after.rows}, text ${before.bodyChars}->${after.bodyChars}, writes ${writes.length - postedBefore}, unchanged=${unchanged}`);
    }
  } finally {
    const report = {
      kind: "k130-k134-read-only-probe",
      testedCodeSha: gitHead(),
      baseUrl,
      generatedAt: new Date().toISOString(),
      rows,
      writes,
    };
    writeFileSync(join(outDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
    note(`report -> ${join(outDir, "report.json")}`);
    await chrome.stop();
  }
}

await main();
