#!/usr/bin/env node
/**
 * WS-009 probe 5 (scratch, never committed). Question: is the Gantt board reachable and laid out on
 * the default Activities window for a planner, and what does its time axis really do under fa?
 * Nothing in Help v26 mentions right-to-left (0 hits across all six corpora), so the axis direction
 * is a CUBI owner decision - but the witness must state measured numbers, not a guess. If the board
 * is visible and measurable, the committed witness gains scenario L12; if it is not reachable
 * without changing the layout, the gap is recorded as uncovered.
 */
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  launchChrome,
  waitForHttp,
  pinWorkspaceLanguage,
} from "file:///C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/apps/web/e2e/preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4314";
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
const out = process.env.CUBI_PROBE_OUT || "C:/Users/SAAM FF/AppData/Local/cubi-pro004/ws009-probe5.json";
const record = { baseUrl, projectId, at: new Date().toISOString(), steps: [] };
function note(id, data) {
  record.steps.push({ id, ...data });
  process.stdout.write(`\n### ${id}\n${JSON.stringify(data).slice(0, 800)}\n`);
}

const READ_GANTT = `(() => {
  const vis = (n) => Boolean(n) && n.getClientRects().length > 0 && n.getBoundingClientRect().width > 0;
  const boards = [...document.querySelectorAll("#cp-gantt .cp-gantt-board, .cp-gantt-board")];
  const board = boards.find(vis) ?? null;
  if (!board) return { present: false, boards: boards.length, hosts: document.querySelectorAll("#cp-gantt").length };
  const br = board.getBoundingClientRect();
  const ticks = [...board.querySelectorAll(".cp-gantt-axis-tick")].filter(vis);
  const boxes = ticks.map((t) => t.getBoundingClientRect());
  const bars = [...board.querySelectorAll(".cp-gantt-bar")].filter(vis);
  const barBoxes = bars.map((b) => b.getBoundingClientRect());
  const cs = getComputedStyle(board);
  return {
    present: true,
    instances: boards.length,
    direction: cs.direction,
    overflowX: board.scrollWidth - board.clientWidth,
    board: { left: Math.round(br.left), right: Math.round(br.right), width: Math.round(br.width) },
    ticks: ticks.length,
    tickTexts: ticks.slice(0, 4).map((t) => (t.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 14)),
    firstTick: boxes.length ? { left: Math.round(boxes[0].left), right: Math.round(boxes[0].right), text: (ticks[0].textContent || "").trim().slice(0, 14) } : null,
    lastTick: boxes.length ? { left: Math.round(boxes[boxes.length - 1].left), right: Math.round(boxes[boxes.length - 1].right), text: (ticks[ticks.length - 1].textContent || "").trim().slice(0, 14) } : null,
    tickStyleLeft: ticks.length ? getComputedStyle(ticks[0]).left : null,
    bars: bars.length,
    firstBar: barBoxes.length ? { left: Math.round(barBoxes[0].left), right: Math.round(barBoxes[0].right) } : null,
    lastBar: barBoxes.length ? { left: Math.round(barBoxes[barBoxes.length - 1].left), right: Math.round(barBoxes[barBoxes.length - 1].right) } : null,
    barStyleLeft: bars.length ? getComputedStyle(bars[0]).left : null,
  };
})()`;

const chrome = await launchChrome();
const page = new Page(chrome.cdp);
try {
  await waitForHttp(`${baseUrl}/preview/health`, 30000);
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
  await sleep(400);
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector("form.persona"))');
  if (!hasPersonas) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((r) => r.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form.persona", "personas");
  }
  await page.evaluate(`(() => { const b = document.querySelector('form.persona button[name="role"][value="planner"]'); if (b) b.click(); return Boolean(b); })()`);
  await page.waitForSelector(`[data-project-id="${projectId}"]`, "project", 25000);
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "rows", 90000);
  await pinWorkspaceLanguage(page, "en");
  await sleep(900);
  note("en", await page.evaluate(READ_GANTT));
  await pinWorkspaceLanguage(page, "fa");
  await sleep(1200);
  note("fa", await page.evaluate(READ_GANTT));
  // Which control switches the bottom layout, in case the board needs it.
  note("layoutControls", await page.evaluate(`(() => {
    const nodes = [...document.querySelectorAll("[data-layout-mode], [data-bottom-layout], [data-desktop-item], select[name*=ottom]")]
      .filter((n) => n.getClientRects().length > 0);
    return nodes.slice(0, 24).map((n) => n.tagName.toLowerCase() + "." + (n.className || "").toString().slice(0, 22) +
      " [" + (n.getAttribute("data-layout-mode") ?? n.getAttribute("data-bottom-layout") ?? n.getAttribute("data-desktop-item") ?? "") + "] " +
      (n.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 18));
  })()`));
  await pinWorkspaceLanguage(page, "en");
} finally {
  const { writeFileSync } = await import("node:fs");
  writeFileSync(out, `${JSON.stringify(record, null, 1)}\n`, "utf8");
  process.stdout.write(`\nPROBE5-WRITTEN ${out}\n`);
  chrome.cdp.close();
  await chrome.stop();
}
