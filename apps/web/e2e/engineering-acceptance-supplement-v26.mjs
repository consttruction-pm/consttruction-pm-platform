#!/usr/bin/env node
/**
 * Engineering operational-acceptance supplement (test-only evidence).
 *
 * This suite changes no product code. It closes the four evidence holes the
 * v26 suites leave open for the operational-acceptance matrix:
 *
 *  1. Bar-edge drag geometry: activity-relationships-v26 aborts with
 *     "the drag did not start on the bar edge". Before calling that a product
 *     gap the real hit geometry is measured (elementFromPoint chain, chart pane
 *     bounds, horizontal scroll), and the gesture is retried with the source
 *     edge brought inside the visible pane.
 *  2. Lag AND Lead editing plus confirmed delete through the arrow context menu,
 *     exercised on the seeded +5d relationship so no drag is a precondition.
 *  3. Activity-level Command Bar / right-click Copy->Paste, Cut->Paste and
 *     Delete executed for real (context-menus-v26 only proves the commands are
 *     enabled), with the persisted effect re-read after a full page reload.
 *  4. The real scope of toolbar Undo: layout journal entries are reversible,
 *     activity clipboard writes are not - recorded as a scope gap, not claimed
 *     as green.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4312 \
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/engineering-acceptance-supplement-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4312";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-04";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const suiteName = "engineering-acceptance-supplement-v26";
const outDir = join(artifactsDir, suiteName);
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `${suiteName}-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const projectId = "preview-rps-01";
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiCalls = [];
const scenarios = [];
const screenshots = [];
const knownGaps = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

/** Badge text uses the typographic minus (U+2212) for a lead. */
function badgeText(badge) {
  return String(badge?.text ?? "").replace(/−/g, "-");
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

/** Every scenario is attempted even after a failure so the matrix stays complete. */
async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
    return true;
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.message ? error.message : error), stack: String(error && error.stack ? error.stack : error) });
    log(`  !! ${String(error && error.message ? error.message : error)}`);
    return false;
  }
}

async function capture(page, name) {
  const file = `${suiteName}/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setViewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await sleep(400);
}

async function clickVisible(page, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const element = [...document.querySelectorAll(${JSON.stringify(selector)})]
      .find((item) => item.getClientRects().length > 0 && !item.disabled);
    if (!element) return false;
    element.click();
    return true;
  })()`);
  assert(clicked, `${label} is missing or disabled`);
  await sleep(400);
}

/** Clicks a command surface (toolbar item, menu item) for a desktop command. */
async function runDesktopCommand(page, command) {
  const result = await page.evaluate(`(() => {
    const selectors = ['[data-desktop-command="${command}"]', '[data-activity-menu-command="${command}"]'];
    for (const selector of selectors) {
      for (const item of document.querySelectorAll(selector)) {
        const visible = item.getClientRects().length > 0;
        if (!visible) continue;
        if (item.disabled) return { found: true, disabled: true, reason: item.getAttribute("title") ?? "" };
        item.click();
        return { found: true, disabled: false, selector };
      }
    }
    return { found: false };
  })()`);
  assert(result.found, `no visible command surface for ${command}`);
  assert(!result.disabled, `${command} is disabled: ${result.reason}`);
  await sleep(500);
  return result;
}

async function commandState(page, command) {
  return page.evaluate(`(() => {
    const items = [...document.querySelectorAll('[data-desktop-command="${command}"]')];
    if (!items.length) return { present: false };
    const item = items.find((entry) => entry.getClientRects().length > 0) ?? items[0];
    return { present: true, disabled: item.disabled, reason: item.getAttribute("title") ?? "" };
  })()`);
}

async function linksState(page) {
  return page.evaluate(`(() => ({
    count: document.querySelectorAll("#cp-gantt [data-gantt-link]").length,
    links: [...document.querySelectorAll("#cp-gantt [data-gantt-link]")].map((path) => ({
      id: path.getAttribute("data-gantt-link"),
      type: path.getAttribute("data-link-type"),
      from: path.getAttribute("data-link-from"),
      to: path.getAttribute("data-link-to"),
    })),
    lagBadges: [...document.querySelectorAll("#cp-gantt [data-gantt-lag-for]")].map((badge) => ({
      relationshipId: badge.getAttribute("data-gantt-lag-for"),
      text: (badge.textContent || "").trim(),
      isLead: badge.classList.contains("is-lead"),
      title: badge.getAttribute("title") ?? "",
    })),
  }))()`);
}

async function waitForLinks(page, expected, label, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  let latest = null;
  while (Date.now() < deadline) {
    latest = await linksState(page);
    if (latest.count === expected) return latest;
    await sleep(150);
  }
  throw new Error(`${label}: ${latest?.count} links, expected ${expected}: ${JSON.stringify(latest?.links?.map((link) => `${link.from}->${link.to}:${link.type}`))}`);
}

async function findLinkByEnds(page, from, to) {
  const state = await linksState(page);
  return state.links.find((link) => link.from === from && link.to === to) ?? null;
}

async function barGeometry(page, id) {
  return page.evaluate(`(() => {
    const row = document.querySelector('#cp-gantt [data-gantt-activity-id="' + ${JSON.stringify(id)} + '"]');
    const bar = row?.querySelector(".cp-gantt-bar[data-gantt-bar-primary='true']");
    if (!bar) return null;
    const rect = bar.getBoundingClientRect();
    const chart = document.querySelector(".cp-gantt-chart");
    const c = chart.getBoundingClientRect();
    const edges = [...bar.querySelectorAll("[data-gantt-link-edge]")].map((handle) => {
      const h = handle.getBoundingClientRect();
      return { edge: handle.dataset.ganttLinkEdge, left: h.left, right: h.right, top: h.top, bottom: h.bottom, pointerEvents: getComputedStyle(handle).pointerEvents };
    });
    const probe = (x, y) => {
      const el = document.elementFromPoint(x, y);
      if (!el) return null;
      return {
        tag: el.tagName.toLowerCase(),
        classes: [...el.classList].join("."),
        inGantt: Boolean(el.closest?.("#cp-gantt")),
        linkEdge: el.closest?.("[data-gantt-link-edge]")?.getAttribute("data-gantt-link-edge") ?? null,
        barActivity: el.closest?.("[data-gantt-activity-id]")?.getAttribute("data-gantt-activity-id") ?? null,
      };
    };
    const midY = Math.round(((rect.top + rect.bottom) / 2) * 10) / 10;
    return {
      bar: { left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, height: rect.height },
      midY,
      pane: { left: c.left, right: c.right, top: c.top, bottom: c.bottom, scrollLeft: chart.scrollLeft, scrollWidth: chart.scrollWidth, clientWidth: chart.clientWidth },
      innerWidth,
      edges,
      probes: {
        finishMinus2: probe(Math.round((rect.right - 2) * 10) / 10, midY),
        finishMinus6: probe(Math.round((rect.right - 6) * 10) / 10, midY),
        finishHandle: edges.find((edge) => edge.edge === "finish") ? probe(Math.round((edges.find((edge) => edge.edge === "finish").left + edges.find((edge) => edge.edge === "finish").right) / 2), midY) : null,
        startPlus2: probe(Math.round((rect.left + 2) * 10) / 10, midY),
      },
    };
  })()`);
}

async function scrollBarEdgeIntoPane(page, id, edge) {
  return page.evaluate(`(() => {
    const row = document.querySelector('#cp-gantt [data-gantt-activity-id="' + ${JSON.stringify(id)} + '"]');
    const bar = row?.querySelector(".cp-gantt-bar[data-gantt-bar-primary='true']");
    const chart = document.querySelector(".cp-gantt-chart");
    if (!bar || !chart) return null;
    const rect = bar.getBoundingClientRect();
    const c = chart.getBoundingClientRect();
    const x = ${JSON.stringify(edge)} === "finish" ? rect.right : rect.left;
    if (x > c.right - 14) chart.scrollLeft += x - (c.right - 40);
    else if (x < c.left + 14) chart.scrollLeft -= (c.left + 40) - x;
    const next = bar.getBoundingClientRect();
    return { scrollLeft: chart.scrollLeft, left: next.left, right: next.right };
  })()`);
}

async function dragState(page) {
  return page.evaluate(`(() => {
    const overlay = document.querySelector("#cp-gantt svg.cp-gantt-link-preview-layer");
    const hint = document.querySelector("[data-gantt-link-hint]");
    const path = document.querySelector(".cp-gantt-link-preview");
    return {
      active: document.querySelectorAll("[data-gantt-link-dragging]").length > 0,
      previewType: overlay?.getAttribute("data-gantt-link-preview") ?? null,
      hasPath: Boolean(path?.getAttribute("d")),
      hintVisible: Boolean(hint && !hint.hidden),
      hintText: (hint?.textContent || "").trim(),
      hintType: hint?.getAttribute("data-gantt-link-type") ?? null,
      targetRow: document.querySelector("#cp-gantt .cp-gantt-row.is-link-target")?.getAttribute("data-gantt-activity-id") ?? null,
    };
  })()`);
}

/** Draws a relationship with native pointer events, after making the edge visible. */
async function drawRelationship(page, { from, fromEdge, to, toEdge }) {
  await page.evaluate(`(() => {
    for (const id of ${JSON.stringify([from, to])}) {
      const row = document.querySelector('#cp-gantt [data-gantt-activity-id="' + id + '"]');
      const chart = document.querySelector(".cp-gantt-chart");
      if (!row || !chart) continue;
      const r = row.getBoundingClientRect();
      const c = chart.getBoundingClientRect();
      if (r.top < c.top || r.bottom > c.bottom) row.scrollIntoView({ block: "center" });
    }
  })()`);
  await sleep(200);
  const scrolledSource = await scrollBarEdgeIntoPane(page, from, fromEdge === "start" ? "start" : "finish");
  await sleep(250);
  let rects = await barGeometry(page, from);
  let targetGeom = await barGeometry(page, to);
  assert(rects, `source bar ${from} is missing`);
  assert(targetGeom, `target bar ${to} is missing`);
  const edgeX = (g, edge) => (edge === "start" ? g.bar.left + 2 : g.bar.right - 2);
  const inside = (g, x) => x > g.pane.left + 1 && x < Math.min(g.pane.right, g.innerWidth) - 1;
  if (!inside(targetGeom, edgeX(targetGeom, toEdge))) {
    await scrollBarEdgeIntoPane(page, to, toEdge === "start" ? "start" : "finish");
    await sleep(250);
    rects = await barGeometry(page, from);
    targetGeom = await barGeometry(page, to);
  }
  const sx = Math.round(edgeX(rects, fromEdge) * 10) / 10;
  const sy = rects.midY;
  const tx = Math.round(edgeX(targetGeom, toEdge) * 10) / 10;
  const ty = targetGeom.midY;
  const geometry = {
    from: { bar: rects.bar, pane: rects.pane, edges: rects.edges, probes: rects.probes, sx, sy, sxInsidePane: inside(rects, sx) },
    to: { bar: targetGeom.bar, pane: targetGeom.pane, tx, ty, txInsidePane: inside(targetGeom, tx) },
    scrolledSource,
  };
  assert(geometry.from.sxInsidePane, `source edge x=${sx} is still outside the visible pane ${JSON.stringify(rects.pane)}`);
  assert(geometry.to.txInsidePane, `target edge x=${tx} is still outside the visible pane ${JSON.stringify(targetGeom.pane)}`);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: sx, y: sy, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: sx, y: sy, button: "left", buttons: 1, clickCount: 1 });
  await sleep(60);
  for (let step = 1; step <= 6; step += 1) {
    const x = sx + ((tx - sx) * step) / 6;
    const y = sy + ((ty - sy) * step) / 6;
    await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10, button: "left", buttons: 1 });
    await sleep(45);
  }
  await sleep(150);
  const during = await dragState(page);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: tx, y: ty, button: "left", buttons: 0, clickCount: 1 });
  await sleep(1200);
  return { geometry, during };
}

/** A point on the rendered arrow hit band for the given relationship. */
async function linkPoint(page, relationshipId) {
  return page.evaluate(`(() => {
    const path = [...document.querySelectorAll("#cp-gantt [data-gantt-link]")]
      .find((item) => item.getAttribute("data-gantt-link") === ${JSON.stringify(relationshipId)});
    if (!path) return null;
    let length = 0;
    try { length = path.getTotalLength(); } catch { return null; }
    const matrix = path.getScreenCTM();
    if (!length || !matrix) return null;
    for (const fraction of [0.5, 0.35, 0.65, 0.25, 0.75, 0.15, 0.85]) {
      const local = path.getPointAtLength(length * fraction);
      const x = Math.round(local.x * matrix.a + local.y * matrix.c + matrix.e);
      const y = Math.round(local.x * matrix.b + local.y * matrix.d + matrix.f);
      if (x < 1 || y < 1 || x >= innerWidth - 1 || y >= innerHeight - 1) continue;
      const hit = document.elementFromPoint(x, y);
      const owner = hit?.closest?.("[data-gantt-link],[data-gantt-link-hit]");
      const ownerId = owner?.getAttribute("data-gantt-link") ?? owner?.getAttribute("data-gantt-link-hit");
      if (ownerId === ${JSON.stringify(relationshipId)}) return { x, y };
    }
    return null;
  })()`);
}

async function rightClickAt(page, x, y) {
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "right", buttons: 2, clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "right", buttons: 0, clickCount: 1 });
  await sleep(300);
}

async function openArrowMenu(page, relationshipId) {
  const point = await linkPoint(page, relationshipId);
  assert(point, `no visible arrow hit point for ${relationshipId}`);
  await rightClickAt(page, point.x, point.y);
  const menu = await page.evaluate(`(() => {
    const menu = document.querySelector(".cp-context-menu");
    if (!menu) return null;
    return {
      commands: [...menu.querySelectorAll("[data-activity-menu-command]")].map((item) => item.getAttribute("data-activity-menu-command")),
      labels: [...menu.querySelectorAll("[data-activity-menu-command]")].map((item) => (item.textContent || "").trim()),
    };
  })()`);
  assert(menu, `the relationship menu did not open for ${relationshipId}`);
  return menu;
}

async function clickMenuCommand(page, command) {
  const clicked = await page.evaluate(`(() => {
    const item = document.querySelector('[data-activity-menu-command="${command}"]');
    if (!item || item.disabled) return false;
    item.click();
    return true;
  })()`);
  assert(clicked, `menu command ${command} is missing or disabled`);
  await sleep(500);
}

async function activityRows(page) {
  return page.evaluate(`(() => {
    const rows = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")];
    return rows.map((row) => {
      const cells = {};
      for (const cell of row.querySelectorAll("td[data-column-id]")) cells[cell.dataset.columnId] = (cell.textContent || "").trim();
      return {
        id: row.dataset.activityId,
        selected: row.getAttribute("aria-selected") === "true",
        depth: Number(row.dataset.wbsDepth ?? 0),
        code: row.querySelector("td[role='gridcell']")?.textContent?.trim() ?? "",
        cells,
      };
    });
  })()`);
}

async function rowIds(page) {
  return (await activityRows(page)).map((row) => row.id);
}

async function clickRow(page, selector) {
  const point = await page.evaluate(`(() => {
    const row = document.querySelector(${JSON.stringify(selector)});
    if (!row) return null;
    row.scrollIntoView({ block: "center", inline: "nearest" });
    const rect = row.getBoundingClientRect();
    return { x: Math.round(rect.left + Math.min(36, Math.max(12, rect.width / 4))), y: Math.round(rect.top + rect.height / 2) };
  })()`);
  assert(point, `row ${selector} is missing`);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: point.x, y: point.y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: point.x, y: point.y, button: "left", buttons: 1, clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x, y: point.y, button: "left", buttons: 0, clickCount: 1 });
  await sleep(400);
}

async function readNotice(page) {
  return page.evaluate(`(() => {
    const notice = document.querySelector("[data-activity-operation-notice]");
    return notice ? { state: notice.dataset.state ?? null, text: (notice.textContent || "").trim() } : null;
  })()`);
}

/**
 * The workspace re-renders after every mutation, which drops the notice node,
 * so the result text has to be read as soon as the command reports.
 */
/**
 * The notice element is replaced by every renderApp() call, so a notice read
 * straight after a command can still return the previous command's text. This
 * helper waits until the notice actually reports something new.
 */
async function waitForNewNotice(page, previousText, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await readNotice(page);
    if (last && last.text && last.text !== previousText) return last;
    await sleep(200);
  }
  return last;
}

async function waitForNotice(page, pattern, timeoutMs = 12000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await readNotice(page);
    if (last && pattern.test(last.text)) return last;
    await sleep(200);
  }
  return last;
}

/** The WBS band an activity row is grouped under, read from the tree order. */
async function rowGroup(page, activityId) {
  return page.evaluate(`(() => {
    const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="${activityId}"]');
    if (!row) return null;
    let node = row.previousElementSibling;
    while (node && !node.dataset.wbsRow) node = node.previousElementSibling;
    const band = node?.dataset.wbsRow ?? null;
    return {
      wbsId: band,
      bandLabel: node ? (node.getAttribute("aria-label") ?? "").trim() : null,
      depth: Number(row.dataset.wbsDepth ?? 0),
      bandDepth: node ? Number(node.dataset.wbsDepth ?? 0) : null,
    };
  })()`);
}

async function expandAllWbs(page) {
  await page.evaluate(`(() => { document.querySelector("[data-wbs-expand-all]")?.click(); })()`);
  await sleep(500);
}

/** Selects a WBS element through its band row in the Activity Table. */
async function selectWbsBand(page, wbsId) {
  const clicked = await page.evaluate(`(() => {
    const row = document.querySelector('#cp-activity-grid tbody tr[data-wbs-row="${wbsId}"]');
    if (!row) return { found: false };
    row.scrollIntoView({ block: "center" });
    row.click();
    return { found: true, ariaSelected: row.getAttribute("aria-selected") ?? null, className: row.className };
  })()`);
  assert(clicked.found, `WBS band row ${wbsId} is missing`);
  await sleep(600);
  return clicked;
}

async function reloadWorkspace(page) {
  await page.reload();
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
  await sleep(1600);
}

function apiCallsFor(fragment, method) {
  return apiCalls.filter((call) => call.url.includes(fragment) && (!method || call.method === method));
}

async function main() {
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  const pendingRequests = new Map();
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    const method = params.request?.method ?? "GET";
    if (method === "GET" || !url.includes("/api/")) return;
    pendingRequests.set(params.requestId, { method, url, postData: params.request?.postData ?? null, at: new Date().toISOString() });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (params.response.status >= 500 && url.includes("/api/")) apiFailures.push({ status: params.response.status, url });
    const entry = pendingRequests.get(params.requestId);
    if (!entry) return;
    entry.status = params.response.status;
    apiCalls.push(entry);
  });
  page.cdp.on("Network.loadingFinished", (params) => {
    const entry = pendingRequests.get(params.requestId);
    if (!entry) return;
    void page.cdp.send("Network.getResponseBody", { requestId: params.requestId })
      .then((body) => { entry.responseBody = body.base64Encoded ? Buffer.from(body.body, "base64").toString("utf8") : body.body; })
      .catch(() => { entry.responseBody = null; });
  });

  const report = {
    contract: "cubi-engineering-acceptance-supplement-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    projectId,
    scenarios,
    screenshots,
    knownGaps,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  function writeReport() {
    report.scenarios = scenarios;
    report.apiCalls = apiCalls;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, `${suiteName}.json`), json);
    writeFileSync(join(evidenceDir, `${suiteName}.json`), json);
  }

  let drawnLink = null;
  let copiedId = null;

  try {
    await setViewport(page, 1366, 768);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const plannerClicked = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(plannerClicked, "Planner login button is missing");
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1800);
    await page.evaluate('document.querySelector("[data-workspace-language]") && (() => { const s = document.querySelector("[data-workspace-language]"); s.value = "en"; s.dispatchEvent(new Event("change", { bubbles: true })); })()');
    await sleep(900);

    // ---------------------------------------------------------------- Gantt
    await scenario("S01", "bar-edge drag geometry is measurable (diagnostic for the relationships-suite abort)", async () => {
      const geometry = await barGeometry(page, "A100");
      assert(geometry, "A100 primary bar is missing");
      assert(geometry.edges.length === 2, `A100 exposes ${geometry.edges.length} link-edge handles`);
      await capture(page, "s01-bar-edge-geometry-en-1366");
      const edgeX = geometry.bar.right - 2;
      return {
        edgeX,
        pressXMinus6: geometry.bar.right - 6,
        paneLeft: geometry.pane.left,
        paneRight: geometry.pane.right,
        innerWidth: geometry.innerWidth,
        marginInsidePane: edgeX - geometry.pane.left,
        barWidth: geometry.bar.width,
        edgeInsidePane: edgeX < geometry.pane.right - 1,
        edgeInsideWindow: edgeX < geometry.innerWidth - 1,
        chartScrollLeft: geometry.pane.scrollLeft,
        chartScrollWidth: geometry.pane.scrollWidth,
        handleRects: geometry.edges,
        elementFromPoint: geometry.probes,
      };
    });

    const drewFs = await scenario("S02", "drawing finish->start from a visible bar edge creates a persisted FS relationship", async () => {
      const before = await waitForLinks(page, 15, "seeded arrows");
      const postsBefore = apiCallsFor("/p6/relationships", "POST").length;
      const drawn = await drawRelationship(page, { from: "A100", fromEdge: "finish", to: "A120", toEdge: "start" });
      assert(drawn.during.active, `the drag did not start on the bar edge: ${JSON.stringify(drawn.geometry.from.probes.finishMinus2)}`);
      assert(drawn.during.previewType === "FS", `preview type is ${drawn.during.previewType}`);
      assert(drawn.during.hintType === "FS" && /^FS — Finish to Start$/.test(drawn.during.hintText), `hint is ${JSON.stringify(drawn.during)}`);
      const after = await waitForLinks(page, before.count + 1, "FS creation");
      const created = after.links.find((link) => link.from === "A100" && link.to === "A120");
      assert(created && created.type === "FS", `created link is ${JSON.stringify(created)}`);
      const posts = apiCallsFor("/p6/relationships", "POST");
      assert(posts.length === postsBefore + 1, `relationship POSTs: ${JSON.stringify(posts.slice(postsBefore).map((call) => call.postData))}`);
      const payload = JSON.parse(posts[postsBefore].postData || "{}");
      assert(payload.predecessor_id === "A100" && payload.successor_id === "A120" && payload.relationship_type === "FS", `POST payload ${posts[postsBefore].postData}`);
      await capture(page, "s02-drawn-fs-from-visible-edge-en-1366");
      drawnLink = created;
      return { relationshipId: created.id, post: payload, during: drawn.during, geometry: { sx: drawn.geometry.from.sx, pane: drawn.geometry.from.pane, scrolled: drawn.geometry.scrolledSource } };
    });

    await scenario("S02b", "an Escape-aborted drag stays inert and the next bar-edge drag still works", async () => {
      // The v26 relationships suite runs an Escape abort immediately before the
      // FS gesture; if that abort left internal state armed, this would fail.
      const abortRects = await barGeometry(page, "A110");
      assert(abortRects, "A110 bar is missing");
      const ax = Math.round(abortRects.bar.right - 2);
      const ay = abortRects.midY;
      const postsBefore = apiCallsFor("/p6/relationships", "POST").length;
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: ax, y: ay, button: "none", buttons: 0 });
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: ax, y: ay, button: "left", buttons: 1, clickCount: 1 });
      await sleep(60);
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: ax + 40, y: ay + 20, button: "left", buttons: 1 });
      await sleep(80);
      const during = await dragState(page);
      await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
      await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
      await sleep(120);
      const aborted = await dragState(page);
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: ax + 40, y: ay + 20, button: "left", buttons: 0, clickCount: 1 });
      await sleep(400);
      assert(during.active, `the abort gesture itself did not arm a drag at x=${ax}: ${JSON.stringify(abortRects.probes.finishMinus2)}`);
      assert(!aborted.active && aborted.previewType === null && aborted.hintType === null, `Escape left the drag active: ${JSON.stringify(aborted)}`);
      assert(apiCallsFor("/p6/relationships", "POST").length === postsBefore, "Escape still persisted a relationship");
      const drawn = await drawRelationship(page, { from: "A145", fromEdge: "finish", to: "A150", toEdge: "start" });
      assert(drawn.during.active, "the drag after the Escape abort did not start");
      const after = await linksState(page);
      const created = after.links.find((link) => link.from === "A145" && link.to === "A150");
      assert(created?.type === "FS", `post-abort created link is ${JSON.stringify(created)}`);
      await capture(page, "s02b-abort-then-draw-en-1366");
      return { relationshipId: created.id, abortArmed: during.active, afterAbort: aborted, post: JSON.parse(apiCallsFor("/p6/relationships", "POST").at(-1).postData || "{}") };
    });

    await scenario("S02c", "the drag arms only when the press lands inside the chart pane (root cause of the v26 abort)", async () => {
      // Same bar, two presses 4px apart: bar.right-6 resolves to the Grid/Gantt
      // splitter (outside #cp-gantt) and starts nothing; bar.right-2 is the
      // documented edge and starts the preview. This is the geometry window the
      // v26 suite's fixed -2px offset depends on.
      const geom = await barGeometry(page, "A100");
      assert(geom, "A100 bar is missing");
      const before = await linksState(page);
      const press = async (offset, targetX, probeKey, geometry) => {
        await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: targetX, y: geometry.midY, button: "none", buttons: 0 });
        await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: targetX, y: geometry.midY, button: "left", buttons: 1, clickCount: 1 });
        await sleep(60);
        for (let step = 1; step <= 3; step += 1) {
          await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: targetX + step * 12, y: geometry.midY + step * 4, button: "left", buttons: 1 });
          await sleep(40);
        }
        const state = await dragState(page);
        // Abandon the gesture so the diagnostic cannot add a relationship.
        await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
        await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
        await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: targetX + 40, y: geometry.midY + 12, button: "left", buttons: 0, clickCount: 1 });
        await sleep(300);
        return { x: targetX, offset, insidePane: targetX > geometry.pane.left, owner: geometry.probes[probeKey], state };
      };
      const outside = await press(6, Math.round(geom.bar.right - 6), "finishMinus6", geom);
      // A press that lands on the splitter may have resized the panes; restore
      // the default Grid/Gantt split and re-measure before the second press.
      await page.evaluate(`(() => { document.querySelector("[data-reset-table-split]")?.click(); })()`);
      await sleep(600);
      const geom2 = await barGeometry(page, "A100");
      const inside = await press(2, Math.round(geom2.bar.right - 2), "finishMinus2", geom2);
      assert(!outside.state.active, `the press at x=${outside.x} (outside the pane, on ${outside.owner?.tag}.${outside.owner?.classes}) still started a drag`);
      assert(inside.state.active, `the press at x=${inside.x} (inside the pane) did not start a drag`);
      const after = await linksState(page);
      assert(after.count === before.count, `the inert press changed the network from ${before.count} to ${after.count}`);
      await capture(page, "s02c-edge-press-window-en-1366");
      return {
        bar: geom.bar,
        paneLeft: geom.pane.left,
        paneRight: geom.pane.right,
        pressOutside: { x: outside.x, owner: outside.owner, dragActive: outside.state.active },
        pressInside: { x: inside.x, owner: inside.owner, dragActive: inside.state.active },
        linksBefore: before.count,
        linksAfter: after.count,
      };
    });

    await scenario("S03", "the arrow context menu edits Lag then Lead on a seeded relationship and both persist", async () => {
      const state = await linksState(page);
      const badge = state.lagBadges[0];
      assert(badge && /\+5d/.test(badge.text), `seeded lag badge is ${JSON.stringify(state.lagBadges)}`);
      const relationshipId = badge.relationshipId;
      const menu = await openArrowMenu(page, relationshipId);
      assert(menu.commands.includes("relationship-edit"), `arrow menu commands ${JSON.stringify(menu.commands)}`);
      await clickMenuCommand(page, "relationship-edit");
      const opened = await page.waitFor(`Boolean(document.querySelector('[data-relationship-edit-form="${relationshipId}"]'))`, "relationship editor", 10000);
      assert(opened, "the relationship editor did not open");
      const original = await page.evaluate(`(() => {
        const form = document.querySelector('[data-relationship-edit-form="${relationshipId}"]');
        return {
          type: form.querySelector('[name="relationship_type"]').value,
          lag: form.querySelector('[name="lag_value"]').value,
          unit: form.querySelector('[name="lag_unit"]').value,
          revision: Number(form.getAttribute("data-relationship-revision")),
        };
      })()`);
      assert(original.revision > 0, `editor revision ${original.revision}`);
      // Lag: +3 working days.
      await page.evaluate(`(() => {
        const form = document.querySelector('[data-relationship-edit-form="${relationshipId}"]');
        form.querySelector('[name="lag_value"]').value = "3";
        form.requestSubmit();
      })()`);
      let lagged = null;
      for (let attempt = 0; attempt < 80 && !(lagged?.lagBadges[0]?.text === "+3d"); attempt += 1) {
        await sleep(200);
        lagged = await linksState(page);
      }
      assert(lagged?.lagBadges[0]?.text === "+3d", `lag badge after edit is ${JSON.stringify(lagged?.lagBadges)}`);
      const lagPatch = apiCallsFor("/p6/relationships", "PATCH").at(-1);
      assert(lagPatch, "no relationship PATCH was observed for the lag edit");
      const lagPayload = JSON.parse(lagPatch.postData || "{}");
      assert(lagPayload.lag_value === "3" && lagPayload.expected_revision === original.revision, `PATCH payload ${lagPatch.postData}`);
      await capture(page, "s03a-lag-edit-plus3d-en-1366");
      // Lead: -2 working days on the same arrow.
      await openArrowMenu(page, relationshipId);
      await clickMenuCommand(page, "relationship-edit");
      await page.waitFor(`Boolean(document.querySelector('[data-relationship-edit-form="${relationshipId}"]'))`, "relationship editor for the lead", 10000);
      await page.evaluate(`(() => {
        const form = document.querySelector('[data-relationship-edit-form="${relationshipId}"]');
        form.querySelector('[name="lag_value"]').value = "-2";
        form.requestSubmit();
      })()`);
      let led = null;
      for (let attempt = 0; attempt < 80 && !(led?.lagBadges[0]?.isLead && badgeText(led.lagBadges[0]) === "-2d"); attempt += 1) {
        await sleep(200);
        led = await linksState(page);
      }
      assert(led?.lagBadges[0]?.isLead && badgeText(led.lagBadges[0]) === "-2d", `lead badge after edit is ${JSON.stringify(led?.lagBadges)}`);
      await reloadWorkspace(page);
      const afterReload = await linksState(page);
      const reloadedBadge = afterReload.lagBadges[0];
      assert(badgeText(reloadedBadge) === "-2d" && reloadedBadge?.isLead, `lead badge after reload is ${JSON.stringify(afterReload.lagBadges)}`);
      await capture(page, "s03b-lead-edit-minus2d-after-reload-en-1366");
      // Restore the fixture value so the seeded network is left as found.
      await openArrowMenu(page, relationshipId);
      await clickMenuCommand(page, "relationship-edit");
      await page.waitFor(`Boolean(document.querySelector('[data-relationship-edit-form="${relationshipId}"]'))`, "relationship editor for the restore", 10000);
      await page.evaluate(`(() => {
        const form = document.querySelector('[data-relationship-edit-form="${relationshipId}"]');
        form.querySelector('[name="relationship_type"]').value = ${JSON.stringify(original.type)};
        form.querySelector('[name="lag_value"]').value = ${JSON.stringify(original.lag)};
        form.querySelector('[name="lag_unit"]').value = ${JSON.stringify(original.unit)};
        form.requestSubmit();
      })()`);
      let restored = null;
      for (let attempt = 0; attempt < 80 && !(restored?.lagBadges[0]?.text === "+5d"); attempt += 1) {
        await sleep(200);
        restored = await linksState(page);
      }
      assert(restored?.lagBadges[0]?.text === "+5d", `restored badge is ${JSON.stringify(restored?.lagBadges)}`);
      return {
        relationshipId,
        original,
        lagPatch: lagPayload,
        leadBadge: reloadedBadge,
        restoredBadge: restored.lagBadges[0],
        patches: apiCallsFor("/p6/relationships", "PATCH").length,
      };
    });

    if (drawnLink) {
      await scenario("S04", "the arrow context menu deletes only after confirmation", async () => {
        const deletesBefore = apiCallsFor("/p6/relationships", "DELETE").length;
        await page.evaluate("window.confirm = () => false");
        await openArrowMenu(page, drawnLink.id);
        const deletable = await page.evaluate(`(() => {
          const item = document.querySelector('[data-activity-menu-command="relationship-delete"]');
          return item ? { present: true, disabled: item.disabled } : { present: false };
        })()`);
        assert(deletable.present && !deletable.disabled, `relationship-delete is not selectable: ${JSON.stringify(deletable)}`);
        await clickMenuCommand(page, "relationship-delete");
        await sleep(700);
        const cancelled = await linksState(page);
        assert(cancelled.links.some((link) => link.id === drawnLink.id), "a cancelled delete still removed the arrow");
        assert(apiCallsFor("/p6/relationships", "DELETE").length === deletesBefore, "a cancelled delete still sent DELETE");
        await page.evaluate("window.confirm = () => true");
        await openArrowMenu(page, drawnLink.id);
        await clickMenuCommand(page, "relationship-delete");
        let gone = null;
        for (let attempt = 0; attempt < 80 && !gone; attempt += 1) {
          await sleep(200);
          const state = await linksState(page);
          if (!state.links.some((link) => link.id === drawnLink.id)) gone = state;
        }
        assert(gone, "the confirmed delete left the arrow in place");
        assert(apiCallsFor("/p6/relationships", "DELETE").length === deletesBefore + 1, "no relationship DELETE was observed");
        await reloadWorkspace(page);
        const afterReload = await linksState(page);
        assert(!afterReload.links.some((link) => link.id === drawnLink.id), "the deleted relationship returned after reload");
        await capture(page, "s04-arrow-delete-confirmed-en-1366");
        return { relationshipId: drawnLink.id, remaining: afterReload.count, deletes: apiCallsFor("/p6/relationships", "DELETE").length };
      });
    } else {
      record("S04", "the arrow context menu deletes only after confirmation", "skipped", {
        reason: "no relationship could be drawn (S02 failed), so arrow delete is only proven by the existing v26 suite on drawn links",
      });
    }

    // ------------------------------------------------------- activity clipboard
    await scenario("S05", "right-click Copy then toolbar Paste creates a real activity copy that survives reload", async () => {
      await expandAllWbs(page);
      const before = await activityRows(page);
      const source = before.find((row) => row.id === "A210");
      assert(source, "A210 is not in the grid");
      await clickRow(page, '#cp-activity-grid tbody tr[data-activity-id="A210"]');
      const selected = (await activityRows(page)).find((row) => row.id === "A210");
      assert(selected?.selected, "clicking the row did not select A210");
      const rect = await page.evaluate(`(() => { const r = document.querySelector('#cp-activity-grid tbody tr[data-activity-id=\\"A210\\"]').getBoundingClientRect(); return { x: Math.round(r.left + 40), y: Math.round(r.top + r.height / 2) }; })()`);
      await rightClickAt(page, rect.x, rect.y);
      const menu = await page.evaluate(`(() => {
        const menu = document.querySelector(".cp-context-menu-portal");
        if (!menu) return null;
        return [...menu.querySelectorAll("[data-activity-menu-command]")].map((item) => ({ command: item.dataset.activityMenuCommand, disabled: item.disabled }));
      })()`);
      assert(menu, "the activity context menu did not open");
      const copyItem = menu.find((item) => item.command === "edit.copy");
      assert(copyItem && !copyItem.disabled, `edit.copy in the activity menu is ${JSON.stringify(copyItem)}`);
      await clickMenuCommand(page, "edit.copy");
      const armedNotice = await waitForNotice(page, /copied|کپی شد/i, 6000);
      assert(armedNotice && /copied|کپی شد/i.test(armedNotice.text), `copy notice is ${JSON.stringify(armedNotice)}`);
      await capture(page, "s05a-copy-armed-en-1366");
      const pasteState = await commandState(page, "edit.paste");
      assert(pasteState.present, "no Paste command surface exists");
      // Paste into the Commissioning WBS element.
      const band = await selectWbsBand(page, "WBS-RPS-COM");
      await runDesktopCommand(page, "edit.paste");
      const posts = apiCallsFor("/p6/activity-operations", "POST");
      assert(posts.length >= 1, "no activity-operations POST was observed for paste");
      const pastePayload = JSON.parse(posts.at(-1).postData || "{}");
      assert(pastePayload.operation === "copy" && Array.isArray(pastePayload.activity_ids) && pastePayload.activity_ids.includes("A210"), `paste payload ${posts.at(-1).postData}`);
      assert(pastePayload.target_wbs_id === "WBS-RPS-COM", `the copy did not target the selected WBS element: ${posts.at(-1).postData}`);
      const pastedNotice = await waitForNewNotice(page, armedNotice.text, 20000);
      await expandAllWbs(page);
      let created = null;
      for (let attempt = 0; attempt < 60 && !created; attempt += 1) {
        await sleep(250);
        const ids = await rowIds(page);
        created = ids.find((id) => !before.some((row) => row.id === id)) ?? null;
      }
      assert(created, "the paste did not add an activity row");
      copiedId = created;
      assert(pastedNotice?.state === "ok" && /copied|کپی شد/i.test(pastedNotice.text), `paste notice is ${JSON.stringify(pastedNotice)}`);
      await capture(page, "s05b-paste-created-copy-en-1366");
      await reloadWorkspace(page);
      await expandAllWbs(page);
      const afterReload = await activityRows(page);
      const copy = afterReload.find((row) => row.id === copiedId);
      assert(copy, `the copy ${copiedId} is missing after reload`);
      const copyGroup = await rowGroup(page, copiedId);
      assert(copyGroup?.wbsId === "WBS-RPS-COM", `the copy is grouped under ${JSON.stringify(copyGroup)} after reload, expected WBS-RPS-COM`);
      const response = JSON.parse(posts.at(-1).responseBody || "{}");
      return {
        copiedId,
        code: copy.code,
        cells: copy.cells,
        sourceCode: source.code,
        bandSelection: band,
        groupAfterReload: copyGroup,
        post: pastePayload,
        serverResult: { created: response.created ?? null, relationships_skipped: response.relationships_skipped ?? null, assignments_created: response.assignments_created ?? null },
        notice: pastedNotice.text,
        rowsAfterReload: afterReload.length,
      };
    });

    await scenario("S06", "Cut then Paste moves the activity to the selected WBS element and the move persists", async () => {
      assert(copiedId, "S05 produced no copy to move");
      await expandAllWbs(page);
      await clickRow(page, `#cp-activity-grid tbody tr[data-activity-id="${copiedId}"]`);
      const preCutNotice = await readNotice(page);
      await runDesktopCommand(page, "edit.cut");
      const cutNotice = await waitForNewNotice(page, preCutNotice?.text ?? "", 10000);
      assert(cutNotice && /cut|برش خورد/i.test(cutNotice.text), `cut notice is ${JSON.stringify(cutNotice)}`);
      const groupBefore = await rowGroup(page, copiedId);
      const moveBand = await selectWbsBand(page, "WBS-RPS-MEP");
      await runDesktopCommand(page, "edit.paste");
      const moveNotice = await waitForNewNotice(page, cutNotice.text, 20000);
      const posts = apiCallsFor("/p6/activity-operations", "POST");
      const movePayload = JSON.parse(posts.at(-1).postData || "{}");
      assert(movePayload.operation === "move" && movePayload.target_wbs_id === "WBS-RPS-MEP", `move payload ${posts.at(-1).postData}`);
      assert(moveNotice?.state === "ok" && /moved|منتقل شد/i.test(moveNotice.text), `move notice is ${JSON.stringify(moveNotice)}`);
      await capture(page, "s06a-cut-paste-moved-en-1366");
      await reloadWorkspace(page);
      await expandAllWbs(page);
      const after = (await activityRows(page)).find((row) => row.id === copiedId);
      assert(after, `the moved activity ${copiedId} is missing after reload`);
      const groupAfter = await rowGroup(page, copiedId);
      assert(groupAfter?.wbsId === "WBS-RPS-MEP", `the copy is grouped under ${JSON.stringify(groupAfter)} after the move, expected WBS-RPS-MEP`);
      assert(apiCallsFor("/p6/activity-operations", "POST").at(-1).status < 400, "the move POST did not succeed");
      return { copiedId, groupBefore, groupAfter, cells: after.cells, bandSelection: moveBand, post: JSON.parse(posts.at(-1).postData || "{}"), notice: moveNotice.text };
    });

    await scenario("S07", "Delete needs a confirmation, cancels cleanly, and the removal persists after reload", async () => {
      assert(copiedId, "S05 produced no copy to delete");
      const deletesBefore = apiCallsFor("/p6/activity-operations", "POST").length;
      await page.evaluate("window.confirm = () => false");
      await clickRow(page, `#cp-activity-grid tbody tr[data-activity-id="${copiedId}"]`);
      const preDeleteNotice = await readNotice(page);
      await runDesktopCommand(page, "edit.delete");
      await sleep(700);
      assert((await rowIds(page)).includes(copiedId), "a cancelled delete still removed the activity");
      assert(apiCallsFor("/p6/activity-operations", "POST").length === deletesBefore, "a cancelled delete still sent an activity operation");
      const cancelledState = await waitForNewNotice(page, preDeleteNotice?.text ?? "", 6000);
      await capture(page, "s07a-delete-cancelled-row-kept-en-1366");
      await page.evaluate("window.confirm = () => true");
      await clickRow(page, `#cp-activity-grid tbody tr[data-activity-id="${copiedId}"]`);
      await runDesktopCommand(page, "edit.delete");
      let gone = false;
      for (let attempt = 0; attempt < 80 && !gone; attempt += 1) {
        await sleep(250);
        gone = !(await rowIds(page)).includes(copiedId);
      }
      assert(gone, `the confirmed delete left ${copiedId} in the grid`);
      const deleteCalls = apiCallsFor("/p6/activity-operations", "POST").slice(deletesBefore);
      assert(deleteCalls.length >= 1, "no delete POST was observed");
      const firstPayload = JSON.parse(deleteCalls[0].postData || "{}");
      assert(firstPayload.operation === "delete" && firstPayload.activity_ids.includes(copiedId), `delete payload ${deleteCalls[0].postData}`);
      const confirmCall = deleteCalls.find((call) => /"confirm_dependencies":\s*true/.test(call.postData ?? "")) ?? null;
      const deleteNotice = await waitForNewNotice(page, cancelledState?.text ?? "", 20000);
      assert(deleteNotice?.state === "ok" && /deleted|حذف شد/i.test(deleteNotice.text), `delete notice is ${JSON.stringify(deleteNotice)}`);
      await reloadWorkspace(page);
      await expandAllWbs(page);
      assert(!(await rowIds(page)).includes(copiedId), `${copiedId} returned after reload`);
      await capture(page, "s07b-delete-confirmed-gone-after-reload-en-1366");
      return {
        copiedId,
        posts: deleteCalls.map((call) => ({ payload: JSON.parse(call.postData || "{}"), status: call.status })),
        secondConfirmation: Boolean(confirmCall),
        notice: deleteNotice.text,
        noticeAfterCancel: cancelledState?.text ?? null,
        rows: (await activityRows(page)).length,
      };
    });

    await scenario("S08", "toolbar Undo reverses layout changes and is documented as out of scope for activity writes", async () => {
      // S05-S07 expand the WBS tree, and an expand state is itself a journalled
      // layout change, so Undo would legitimately be enabled here. Reload to get
      // an empty in-memory journal and a real at-rest baseline.
      await reloadWorkspace(page);
      const before = await page.evaluate(`(() => ({
        scale: document.querySelector(".cp-gantt-scale-button.is-active")?.dataset.ganttScale ?? null,
        undo: (() => { const item = document.querySelector('[data-desktop-command="edit.undo"]'); return item ? { disabled: item.disabled, reason: item.getAttribute("title") ?? "" } : null; })(),
      }))()`);
      assert(before.scale, "no active Gantt scale button");
      assert(before.undo?.disabled, `Undo is not disabled on a freshly loaded workspace: ${JSON.stringify(before.undo)}`);
      const target = ["day", "week", "month"].find((mode) => mode !== before.scale);
      await clickVisible(page, `[data-gantt-scale="${target}"]`, `${target} scale`);
      await sleep(700);
      const changed = await page.evaluate(`(() => ({
        scale: document.querySelector(".cp-gantt-scale-button.is-active")?.dataset.ganttScale ?? null,
        undo: (() => { const item = document.querySelector('[data-desktop-command="edit.undo"]'); return item ? { disabled: item.disabled, reason: item.getAttribute("title") ?? "" } : null; })(),
      }))()`);
      assert(changed.scale === target, `scale button state is ${changed.scale}`);
      assert(!changed.undo?.disabled, `Undo stayed disabled after a layout change: ${JSON.stringify(changed.undo)}`);
      const rowsBeforeUndo = await rowIds(page);
      await runDesktopCommand(page, "edit.undo");
      let restored = null;
      for (let attempt = 0; attempt < 40 && !restored; attempt += 1) {
        await sleep(200);
        const scale = await page.evaluate(`document.querySelector(".cp-gantt-scale-button.is-active")?.dataset.ganttScale ?? null`);
        if (scale === before.scale) restored = scale;
      }
      assert(restored === before.scale, `Undo did not restore the ${before.scale} scale`);
      await capture(page, "s08-layout-undo-restored-scale-en-1366");
      // Activity writes above are not covered by that journal; prove it, do not
      // just cite the source line: Undo rolled the layout back but left the
      // activity writes exactly where the server put them.
      const rowsAfterUndo = await rowIds(page);
      const undoAfterActivityWrites = await commandState(page, "edit.undo");
      assert(!rowsAfterUndo.includes(copiedId), `Undo resurrected the deleted activity ${copiedId}; activity writes are undoable`);
      assert(rowsAfterUndo.length === rowsBeforeUndo.length, `Undo changed the activity rows from ${rowsBeforeUndo.length} to ${rowsAfterUndo.length}`);
      knownGaps.push({
        id: "undo-scope",
        capability: "Command Bar > Undo for activity clipboard writes",
        status: "gap",
        detail: "edit.undo is wired to undoLayout() only (apps/web/src/main.ts:2363). Copy/Cut/Paste/Delete on activities are therefore not reversible through the Command Bar; the layout journal is.",
        evidence: { undoAfterActivityWrites, rowsBeforeUndo: rowsBeforeUndo.length, rowsAfterUndo: rowsAfterUndo.length, deletedActivityStillGone: !rowsAfterUndo.includes(copiedId), source: "apps/web/src/main.ts:2363-2368, apps/web/src/workspace-desktop-shell.ts:1136" },
      });
      return { scaleBefore: before.scale, scaleChangedTo: changed.scale, restoredTo: restored, rowsBeforeUndo: rowsBeforeUndo.length, rowsAfterUndo: rowsAfterUndo.length, undoAfterActivityWrites };
    });
      const changed = await page.evaluate(`(() => ({
        scale: document.querySelector(".cp-gantt-scale-button.is-active")?.dataset.ganttScale ?? null,
        undo: (() => { const item = document.querySelector('[data-desktop-command="edit.undo"]'); return item ? { disabled: item.disabled, reason: item.getAttribute("title") ?? "" } : null; })(),
      }))()`);
      assert(changed.scale === target, `scale button state is ${changed.scale}`);
      assert(!changed.undo?.disabled, `Undo stayed disabled after a layout change: ${JSON.stringify(changed.undo)}`);
      await runDesktopCommand(page, "edit.undo");
      let restored = null;
      for (let attempt = 0; attempt < 40 && !restored; attempt += 1) {
        await sleep(200);
        const scale = await page.evaluate(`document.querySelector(".cp-gantt-scale-button.is-active")?.dataset.ganttScale ?? null`);
        if (scale === before.scale) restored = scale;
      }
      assert(restored === before.scale, `Undo did not restore the ${before.scale} scale`);
      await capture(page, "s08-layout-undo-restored-scale-en-1366");
      // Activity writes above are not covered by that journal; record the scope.
      const undoAfterActivityWrites = await commandState(page, "edit.undo");
      knownGaps.push({
        id: "undo-scope",
        capability: "Command Bar > Undo for activity clipboard writes",
        status: "gap",
        detail: "edit.undo is wired to undoLayout() only (apps/web/src/main.ts:2363). Copy/Cut/Paste/Delete on activities are therefore not reversible through the Command Bar; the layout journal is.",
        evidence: { undoAfterActivityWrites, source: "apps/web/src/main.ts:2363-2368, apps/web/src/workspace-desktop-shell.ts:1136" },
      });
      return { scaleBefore: before.scale, scaleChangedTo: changed.scale, restoredTo: restored, undoAfterActivityWrites };
    });

    assert(exceptions.length === 0, `runtime exceptions: ${exceptions.join(" | ")}`);
    assert(consoleErrors.length === 0, `console errors: ${consoleErrors.join(" | ")}`);
    assert(apiFailures.length === 0, `API 5xx: ${JSON.stringify(apiFailures)}`);
  } finally {
    writeReport();
    await chrome.stop();
  }
}

main().then(() => {
  const passed = scenarios.filter((entry) => entry.status === "pass").length;
  const failed = scenarios.filter((entry) => entry.status === "fail");
  log(`\n${passed}/${scenarios.length} scenarios passed`);
  log(`SUPPLEMENT MATRIX COMPLETE passed=${passed} failed=${failed.length} total=${scenarios.length}`);
  if (failed.length) {
    log(`FAILED SCENARIOS: ${failed.map((entry) => `${entry.id} ${entry.name}`).join(" | ")}`);
    process.exit(1);
  }
  log(`ALL ${scenarios.length} SCENARIOS PASS`);
  process.exit(0);
}).catch((error) => {
  log(`\nFAILED: ${error && error.stack ? error.stack : error}`);
  process.exit(1);
});
