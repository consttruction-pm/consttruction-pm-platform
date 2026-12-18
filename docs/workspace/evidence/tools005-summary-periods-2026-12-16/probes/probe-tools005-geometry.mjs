#!/usr/bin/env node
/**
 * Shape probe 5 for the TOOLS-005 witness (throwaway, not evidence).
 *
 * The S5 screenshots of runs 2 and 3 came out byte-identical, which is only legitimate if the
 * summarized_at column — the one cell whose text differs between runs — is never inside the painted
 * box. This probe reads the real dialog on the run-3 database and reports the geometry of the spread
 * table, its scroll container, and the last column's cell rect, so the identical captures are either
 * explained or exposed.
 *
 * Usage: CUBI_PREVIEW_URL=http://127.0.0.1:4293 node e2e/probe-tools005-geometry.mjs
 */

import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4293";
const outDir = join(artifactsDir, "probe-tools005");
mkdirSync(outDir, { recursive: true });
const PROJECT = "preview-rps-01";
const dialogSelector = 'dialog[data-desktop-dialog="summarize"]';
const dump = { baseUrl, project: PROJECT };

async function main() {
  await waitForHttp(`${baseUrl}/preview/health`, 30000);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Project administrator"));
    if (button) button.click();
  })()`);
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project card", 30000);
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(1200);

  const focused = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"]');
    if (!trigger) return "no trigger";
    trigger.focus();
    return document.activeElement === trigger ? "focused" : "refused";
  })()`);
  console.log(`tools trigger focus ${focused}`);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "t", code: "KeyT", windowsVirtualKeyCode: 84, nativeVirtualKeyCode: 84, modifiers: 1 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "t", code: "KeyT", windowsVirtualKeyCode: 84, nativeVirtualKeyCode: 84, modifiers: 1 });
  await sleep(600);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "z", code: "KeyZ", windowsVirtualKeyCode: 90, nativeVirtualKeyCode: 90 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "z", code: "KeyZ", windowsVirtualKeyCode: 90, nativeVirtualKeyCode: 90 });
  await sleep(1200);
  let raised = await page.evaluate(`(() => Boolean(document.querySelector(${JSON.stringify(`${dialogSelector}[open]`)})))()`);
  dump.chord_raised = raised;
  console.log(`chord raised dialog ${raised}`);
  if (!raised) {
    // Throwaway probe: fall back to clicking the menu entry so the geometry can still be read.
    await page.click('[data-desktop-menu="tools"]');
    await sleep(600);
    dump.menu_items = await page.evaluate(`(() => [...document.querySelectorAll("[data-desktop-item]")].map((node) => node.dataset.desktopItem))()`);
    console.log(`menu items ${JSON.stringify(dump.menu_items)}`);
    await page.click('[data-desktop-item="tools.summarize.open-projects"]');
    await sleep(1500);
  }
  await page.waitForSelector(`${dialogSelector}[open]`, "summarize dialog", 20000);
  await sleep(1500);

  dump.geometry = await page.evaluate(`(() => {
    const rect = (node) => {
      if (!node) return null;
      const r = node.getBoundingClientRect();
      return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height), right: Math.round(r.right), bottom: Math.round(r.bottom) };
    };
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    const table = dialog?.querySelector("[data-summarize-spread-table]");
    const chain = [];
    let node = table;
    while (node && node !== document.body) {
      const style = getComputedStyle(node);
      chain.push({
        tag: node.tagName.toLowerCase(),
        attrs: [...node.attributes].map((a) => a.name).filter((n) => n.startsWith("data-")).join(","),
        overflowX: style.overflowX,
        scrollWidth: node.scrollWidth,
        clientWidth: node.clientWidth,
        scrollLeft: node.scrollLeft,
        rect: rect(node),
      });
      node = node.parentElement;
    }
    const header = [...(table?.querySelectorAll("thead th") ?? [])].map((cell) => (cell.textContent || "").trim());
    const row = table?.querySelector("[data-summarize-spread]");
    const cells = [...(row?.querySelectorAll("td") ?? [])].map((cell, index) => {
      const r = cell.getBoundingClientRect();
      return {
        index,
        text: (cell.textContent || "").trim().slice(0, 46),
        rect: { x: Math.round(r.x), right: Math.round(r.right), w: Math.round(r.width) },
        viewportVisible: r.right > 0 && r.left < window.innerWidth,
      };
    });
    return {
      header,
      rowCount: table?.querySelectorAll("[data-summarize-spread]").length ?? 0,
      cells,
      chain,
      tableRect: rect(table),
      dialogRect: rect(dialog),
      innerWidth: window.innerWidth,
    };
  })()`);

  console.log(`headers ${JSON.stringify(dump.geometry.header)}`);
  console.log(`rows ${dump.geometry.rowCount} tableRect ${JSON.stringify(dump.geometry.tableRect)} dialogRect ${JSON.stringify(dump.geometry.dialogRect)} innerWidth ${dump.geometry.innerWidth}`);
  for (const cell of dump.geometry.cells) console.log(`cell ${cell.index} ${JSON.stringify(cell)}`);
  for (const link of dump.geometry.chain.slice(0, 6)) {
    console.log(`chain ${link.tag}[${link.attrs}] overflowX=${link.overflowX} scrollWidth=${link.scrollWidth} clientWidth=${link.clientWidth} scrollLeft=${link.scrollLeft} right=${link.rect?.right}`);
  }

  const shot = await page.screenshot("probe5-spread-geometry.png");
  dump.screenshot = shot ?? null;
  writeFileSync(join(outDir, "geometry.json"), JSON.stringify(dump, null, 2));
  console.log(`wrote ${join(outDir, "geometry.json")}`);
  await page.cdp.send("Browser.close").catch(() => {});
}

main().then(
  () => { console.log("probe5_exit=0"); process.exit(0); },
  (error) => { console.log(`probe5_exit=1 ${String(error && error.stack ? error.stack : error)}`); process.exit(1); },
);
