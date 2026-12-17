#!/usr/bin/env node
/**
 * WS-009 probe 6 (scratch, never committed). Probe 5 measured .cp-gantt-board, which styles.css:6257
 * makes overflow:hidden; the real horizontal scroller is an ancestor (.cp-gantt-chart, styles.css:6278,
 * overflow:auto). So probe 5's "overflowX 0 with ticks past the frame" says nothing about reachability.
 * This probe walks the ancestor chain, records the scroller geometry in both directions, counts the
 * children that fall outside the scroller's client rect, then scrolls to each end and re-measures to
 * prove whether every tick and bar is reachable. Numbers only, no assertions - L12 is written from this.
 */
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  launchChrome,
  waitForHttp,
  pinWorkspaceLanguage,
} from "file:///C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/apps/web/e2e/preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4315";
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
const out = process.env.CUBI_PROBE_OUT || "C:/Users/SAAM FF/AppData/Local/cubi-pro004/ws009-probe6.json";
const record = { baseUrl, projectId, at: new Date().toISOString(), steps: [] };
function note(id, data) {
  record.steps.push({ id, ...data });
  process.stdout.write(`\n### ${id}\n${JSON.stringify(data).slice(0, 1400)}\n`);
}

const FIND_SCROLLER = `(() => {
  const vis = (n) => Boolean(n) && n.getClientRects().length > 0 && n.getBoundingClientRect().width > 0;
  const boards = [...document.querySelectorAll(".cp-gantt-board")].filter(vis);
  const board = boards[0] ?? null;
  if (!board) return { present: false };
  const chain = [];
  const self = board;
  let el = board.querySelector(".cp-gantt-chart") ?? board.parentElement, depth = 0;
  while (el && depth < 8) {
    const cs = getComputedStyle(el);
    if (el.scrollWidth - el.clientWidth > 0 || /auto|scroll/.test(cs.overflowX)) {
      chain.push({
        path: el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") + "." + (el.className || "").toString().split(" ").filter(Boolean).slice(0, 2).join("."),
        overflowX: cs.overflowX, direction: cs.direction,
        clientWidth: el.clientWidth, scrollWidth: el.scrollWidth, delta: el.scrollWidth - el.clientWidth,
        scrollLeft: Math.round(el.scrollLeft), fromEnd: Math.round(el.scrollWidth - el.clientWidth - el.scrollLeft),
        contentWidthVar: cs.getPropertyValue("--cp-gantt-content-width").trim(),
      });
    }
    el = el.parentElement; depth += 1;
  }
  const bcs = getComputedStyle(self);
  return { present: true, instances: boards.length, board: { overflowX: bcs.overflowX, delta: self.scrollWidth - self.clientWidth, clientWidth: self.clientWidth, contentWidthVar: bcs.getPropertyValue("--cp-gantt-content-width").trim() }, chain };
})()`;

const MEASURE = `(() => {
  const vis = (n) => Boolean(n) && n.getClientRects().length > 0;
  const board = [...document.querySelectorAll(".cp-gantt-board")].filter(vis)[0];
  if (!board) return { present: false };
  let sc = board.querySelector(".cp-gantt-chart");
  if (sc && sc.scrollWidth - sc.clientWidth <= 0) {
    let p = board.parentElement, d = 0;
    while (p && d < 8) { if (p.scrollWidth - p.clientWidth > 0 && /auto|scroll/.test(getComputedStyle(p).overflowX)) { sc = p; break; } p = p.parentElement; d += 1; }
  }
  const scroller = (sc && sc.scrollWidth - sc.clientWidth > 0) ? sc : null;
  const clip = scroller ? scroller.getBoundingClientRect() : board.getBoundingClientRect();
  const row = (n) => {
    const r = n.getBoundingClientRect();
    return {
      text: (n.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 12),
      left: Math.round(r.left), right: Math.round(r.right),
      outside: r.right <= clip.left || r.left >= clip.right ? 1 : 0,
      styleLeft: getComputedStyle(n).left, styleRight: getComputedStyle(n).right,
    };
  };
  const ticks = [...board.querySelectorAll(".cp-gantt-axis-tick")].filter(vis).map(row);
  const bars = [...board.querySelectorAll(".cp-gantt-bar")].filter(vis).map(row);
  return {
    present: true,
    scroller: scroller ? (scroller.id || (scroller.className || "").toString().slice(0, 40)) : null,
    scrollerScrollWidth: scroller ? scroller.scrollWidth : null, scrollerClientWidth: scroller ? scroller.clientWidth : null,
    scrollerDirection: scroller ? getComputedStyle(scroller).direction : null,
    clip: { left: Math.round(clip.left), right: Math.round(clip.right), width: Math.round(clip.width) },
    scrollLeft: scroller ? Math.round(scroller.scrollLeft) : null,
    fromEnd: scroller ? Math.round(scroller.scrollWidth - scroller.clientWidth - scroller.scrollLeft) : null,
    delta: scroller ? scroller.scrollWidth - scroller.clientWidth : 0,
    ticks: ticks.length, ticksOutside: ticks.filter((t) => t.outside).length,
    tickFirst: ticks[0] ?? null, tickLast: ticks[ticks.length - 1] ?? null,
    bars: bars.length, barsOutside: bars.filter((b) => b.outside).length,
    barFirst: bars[0] ?? null, barLast: bars[bars.length - 1] ?? null,
  };
})()`;

const SCROLL_TO = (where) => `(() => {
  const vis = (n) => Boolean(n) && n.getClientRects().length > 0;
  const board = [...document.querySelectorAll(".cp-gantt-board")].filter(vis)[0];
  if (!board) return null;
  let sc = board.querySelector(".cp-gantt-chart");
  if (sc && sc.scrollWidth - sc.clientWidth <= 0) {
    let p = board.parentElement, d = 0;
    while (p && d < 8) { if (p.scrollWidth - p.clientWidth > 0 && /auto|scroll/.test(getComputedStyle(p).overflowX)) { sc = p; break; } p = p.parentElement; d += 1; }
  }
  if (!sc || sc.scrollWidth - sc.clientWidth <= 0) return "no-scroller";
  sc.scrollLeft = ${where === "start" ? "-99999" : "99999"};
  return { scrollLeft: Math.round(sc.scrollLeft), fromEnd: Math.round(sc.scrollWidth - sc.clientWidth - sc.scrollLeft) };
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
  await page.evaluate('(() => { const b = document.querySelector(\'form.persona button[name="role"][value="planner"]\'); if (b) b.click(); return Boolean(b); })()');
  await page.evaluate('document.querySelector(\'[data-project-id="preview-rps-01"]\')?.click()', { awaitPromise: false });
  await page.waitForSelector(`[data-project-id="${projectId}"]`, "project", 25000);
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "rows", 90000);
  for (const lang of ["en", "fa"]) {
    await pinWorkspaceLanguage(page, lang);
    await sleep(1400);
    note(`${lang}-chain`, await page.evaluate(FIND_SCROLLER));
    note(`${lang}-load`, await page.evaluate(MEASURE));
    note(`${lang}-scrolled-end`, {
      set: await page.evaluate(SCROLL_TO("end")),
      read: await page.evaluate(MEASURE),
    });
    note(`${lang}-scrolled-start`, {
      set: await page.evaluate(SCROLL_TO("start")),
      read: await page.evaluate(MEASURE),
    });
  }
  await pinWorkspaceLanguage(page, "en");
} finally {
  const { writeFileSync } = await import("node:fs");
  writeFileSync(out, `${JSON.stringify(record, null, 1)}\n`, "utf8");
  process.stdout.write(`\nPROBE6-WRITTEN ${out}\n`);
  chrome.cdp.close();
  await chrome.stop();
}
