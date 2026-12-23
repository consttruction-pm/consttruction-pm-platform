#!/usr/bin/env node
/**
 * Version 26 timescale drag acceptance for the Gantt (ACT-008).
 *
 * Help v26 User Guide, "Move around a Gantt Chart", printed p.9 of 37 of that
 * manual (`docs/reference/help/user-guide-v26/pages.txt` 10908-10922), gives two
 * gestures on the timescale and one tip:
 *
 *   "To change the timeperiod for which the Gantt Chart displays activities, move
 *   the mouse pointer over the major time unit of the timescale until the mouse
 *   pointer turns into a hand. Click and hold the mouse button while dragging it.
 *   To move backward in time, drag the mouse pointer to the right. To move forward
 *   in time, drag the mouse pointer to the left."
 *
 *   "To expand or contract the Gantt chart's visible area, move the mouse over the
 *   minor time unit of the timescale. Click the mouse button down and hold it. To
 *   expand the Gantt Chart, drag the mouse pointer to the right. To contract the
 *   Gantt Chart, drag the mouse pointer to the left."
 *
 *   Tip: "You can also use the horizontal scroll bar at the bottom of the Gantt
 *   Chart to change the timeperiod for which the layout is displaying information."
 *
 * So one row of the timescale is a pan handle and the other is a width handle, and
 * this harness drags each of them in the browser with real pointer events and
 * measures what moved: the printed dates and the drawn window (pan), the rendered
 * width of the same dates (stretch), nothing else. The five toolbar scales, the
 * both-panes scroll sync and the scroll-bar tip belong to `activity-scale-v26`,
 * `gantt-options-v26` and `gantt-scroll-sync-v26`; this file witnesses only the two
 * drags, which no earlier harness did - the matrix row said so itself: "free pan and
 * continuous pixel fit not audited".
 *
 * The gestures are presentation state, and that boundary is measured rather than
 * asserted: scenario 11 names every non-GET request the drag windows produced and
 * compares the schedule as the server holds it, and scenario 12 records what a
 * reload does and does not bring back.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4197 \
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/gantt-pan-zoom-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-23";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "gantt-pan-zoom-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `gantt-pan-zoom-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT_ID = "preview-rps-01";
const DAY_MS = 86_400_000;

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
// The row's clause is that these drags change what is drawn and nothing else, and
// the only way to show that in a browser is the request log plus the stored cells:
// same recorder shape as activity-group-sort-v26.mjs and activity-wbs-collapse-v26.mjs.
const writeRequests = [];
const scenarios = [];
const scenarioErrors = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body, details = {}) {
  log(`\n[${id}] ${name}`);
  try {
    const observed = (await body()) ?? {};
    record(id, name, "pass", { ...details, ...observed });
    return true;
  } catch (error) {
    record(id, name, "fail", { ...details, error: String(error && error.stack ? error.stack : error) });
    scenarioErrors.push(error);
    return false;
  }
}

async function capture(page, name) {
  const file = `gantt-pan-zoom-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setViewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await sleep(500);
}

async function setLanguage(page, locale) {
  const changed = await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    if (select.value === ${JSON.stringify(locale)}) return true;
    select.value = ${JSON.stringify(locale)};
    if (select.value !== ${JSON.stringify(locale)}) return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `language selector did not accept ${locale}`);
  await sleep(1100);
}

/**
 * Everything a drag is allowed to change, and everything it is not, read out of the
 * live document. The bar percentages come from the element's own inline box so the
 * arithmetic below compares the drawn geometry against the window the board itself
 * publishes, never against a copied pixel figure.
 */
const boardState = `(() => {
  const board = document.querySelector("#cp-gantt .cp-gantt-board");
  if (!board) return { present: false };
  const chart = board.querySelector(".cp-gantt-chart");
  const axis = board.querySelector(".cp-gantt-axis");
  const rawWidth = board.style.getPropertyValue("--cp-gantt-content-width") || "";
  const contentWidthPx = Number.parseFloat(rawWidth);
  const panRows = [...board.querySelectorAll("[data-gantt-axis-pan]")];
  const stretchRows = [...board.querySelectorAll("[data-gantt-axis-stretch]")];
  const ticks = [...board.querySelectorAll("[data-gantt-tick]")];
  const barBox = (activityId, kind) => {
    const row = board.querySelector('[data-gantt-activity-id="' + activityId + '"]');
    const bar = row ? row.querySelector('[data-gantt-bar-kind="' + kind + '"]') : null;
    if (!bar) return null;
    const rect = bar.getBoundingClientRect();
    return {
      left: bar.style.left,
      width: bar.style.width,
      leftPx: Math.round(rect.left * 10) / 10,
      widthPx: Math.round(rect.width * 10) / 10,
      visible: rect.width > 0,
    };
  };
  const sample = [...board.querySelectorAll("[data-gantt-activity-id]")]
    .map((row) => row.getAttribute("data-gantt-activity-id"))
    .filter((id) => Boolean(barBox(id, "task")))
    .slice(0, 5);
  return {
    present: true,
    panDays: Number(board.getAttribute("data-gantt-pan-days")),
    zoom: Number(board.getAttribute("data-gantt-zoom")),
    scaleMode: board.getAttribute("data-gantt-scale-mode") || "",
    windowDays: Number(board.getAttribute("data-gantt-days")),
    windowStart: board.getAttribute("data-gantt-window-start") || "",
    windowEnd: board.getAttribute("data-gantt-window-end") || "",
    rawContentWidth: rawWidth,
    contentWidthPx: Number.isFinite(contentWidthPx) ? contentWidthPx : null,
    axisWidthPx: axis ? Math.round(axis.getBoundingClientRect().width * 10) / 10 : null,
    chartScrollWidth: chart ? chart.scrollWidth : null,
    chartClientWidth: chart ? chart.clientWidth : null,
    panRows: panRows.map((row) => ({
      unit: row.getAttribute("data-gantt-axis-pan") || "",
      groupUnit: row.getAttribute("data-timescale-group-unit") || "",
      cursor: getComputedStyle(row).cursor,
      widthPx: Math.round(row.getBoundingClientRect().width * 10) / 10,
    })),
    stretchRows: stretchRows.map((row) => ({
      className: row.className,
      cursor: getComputedStyle(row).cursor,
      widthPx: Math.round(row.getBoundingClientRect().width * 10) / 10,
    })),
    firstTick: ticks.length ? ticks[0].getAttribute("data-gantt-tick") : "",
    lastTick: ticks.length ? ticks[ticks.length - 1].getAttribute("data-gantt-tick") : "",
    tickDates: ticks.map((tick) => tick.getAttribute("data-gantt-tick") || ""),
    bars: Object.fromEntries(sample.map((id) => [id, { task: barBox(id, "task"), progress: barBox(id, "progress") }])),
    barCount: board.querySelectorAll("[data-gantt-bar-kind]").length,
    dir: document.documentElement.dir || document.documentElement.getAttribute("dir") || "ltr",
    viewport: { width: window.innerWidth, height: window.innerHeight },
    pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
  };
})()`;

async function readBoard(page) {
  const state = await page.evaluate(boardState);
  assert(state && state.present !== false, "the Gantt board is not in the document");
  return state;
}

/** The first task bar the pane actually draws, so every geometry claim has a subject. */
function firstBar(state) {
  const entries = Object.entries(state.bars ?? {}).filter(([, box]) => box?.task?.visible);
  assert(entries.length > 0, "the board drew no visible task bar to measure");
  return { id: entries[0][0], task: entries[0][1].task, progress: entries[0][1].progress };
}

function signed(value) {
  return `${value > 0 ? "+" : ""}${value}`;
}

function dayDelta(from, to) {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / DAY_MS);
}

function percentOf(box, field) {
  const match = /^([-\d.]+)%$/.exec(box?.[field] ?? "");
  return match ? Number(match[1]) : Number.NaN;
}

/**
 * One of Help's drags, as the browser receives it: a pressed pointer that travels in
 * four measured steps and is released. The events go to viewport coordinates over the
 * timescale row, which is what makes this a gesture witness rather than a call of the
 * state setter - the same CDP idiom activity-network-options-v26.mjs uses for node drags.
 */
/**
 * A point that is on the given timescale row and inside the chart pane. The anchor
 * follows the intended direction — a drag to the right starts near the left edge of the
 * visible row and a drag to the left near the right edge — so the pointer really travels
 * the distance the gesture is measured against instead of running into the pane's edge.
 */
async function pointOn(page, selector, dx) {
  return page.evaluate(`(() => {
    const board = document.querySelector("#cp-gantt .cp-gantt-board");
    const chart = board ? board.querySelector(".cp-gantt-chart") : null;
    const row = board ? board.querySelector(${JSON.stringify(selector)}) : null;
    if (!row || !chart) return null;
    const rect = row.getBoundingClientRect();
    const pane = chart.getBoundingClientRect();
    const left = Math.max(rect.left, pane.left);
    const right = Math.min(rect.right, pane.right);
    if (right - left < 160) return null;
    const x = ${Number(dx)} > 0 ? left + 60 : right - 60;
    return { x: Math.round(x), y: Math.round((rect.top + rect.bottom) / 2), span: Math.round(right - left), width: Math.round(rect.width * 10) / 10 };
  })()`);
}

/** Keeps a synthetic pointer inside the 1366x768 window this harness runs at. */
function inside(x, y) {
  return {
    x: Math.min(1360, Math.max(2, Math.round(x))),
    y: Math.min(760, Math.max(2, Math.round(y))),
  };
}

async function dragAxis(page, selector, dx) {
  const start = await pointOn(page, selector, dx);
  assert(start, `no visible timescale stretch of ${selector} to hold and drag`);
  const end = inside(start.x + dx, start.y);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: start.x, y: start.y, button: "none", buttons: 0 });
  await sleep(120);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: start.x, y: start.y, button: "left", buttons: 1, clickCount: 1 });
  for (let step = 1; step <= 4; step += 1) {
    const at = inside(start.x + (dx * step) / 4, start.y);
    await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: at.x, y: at.y, button: "left", buttons: 1 });
    await sleep(90);
  }
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: end.x, y: end.y, button: "left", buttons: 0, clickCount: 1 });
  await page.waitFor(`(() => { const b = document.querySelector("#cp-gantt .cp-gantt-board"); return Boolean(b) && b.getAttribute("data-gantt-axis-drag") === null; })()`, "the axis gesture finished", 6000);
  await sleep(500);
  return { ...start, dx, travelled: end.x - start.x };
}

/**
 * A wild drag: the pointer leaves the timescale row, crosses the chart body, and is
 * released somewhere else in the window. The listeners belong to the workspace container,
 * not to the dragged row, so the gesture is expected to keep following the pointer
 * instead of tearing itself halfway through.
 */
async function wildDragAxis(page, selector, dx, dy) {
  const start = await pointOn(page, selector, dx);
  assert(start, `no visible timescale stretch of ${selector} to hold and drag`);
  const end = inside(start.x + dx, start.y + dy);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: start.x, y: start.y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: start.x, y: start.y, button: "left", buttons: 1, clickCount: 1 });
  for (let step = 1; step <= 10; step += 1) {
    const at = inside(start.x + (dx * step) / 10, start.y + (dy * step) / 10);
    await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: at.x, y: at.y, button: "left", buttons: 1 });
    await sleep(70);
  }
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: end.x, y: end.y, button: "left", buttons: 0, clickCount: 1 });
  await page.waitFor(`(() => { const b = document.querySelector("#cp-gantt .cp-gantt-board"); return Boolean(b) && b.getAttribute("data-gantt-axis-drag") === null; })()`, "the wild gesture finished", 6000);
  await sleep(500);
  return { ...start, travelled: end.x - start.x };
}

/** Back to the data-anchored window: reload, and put the timescale back on days. */
async function resetView(page, logLines) {
  await page.reload("#cp-gantt [data-gantt-activity-id]", "reload to reset the timescale gesture");
  await sleep(1200);
  await page.click('[data-gantt-scale="day"]');
  await page.waitForSelector("#cp-gantt [data-gantt-activity-id]", "day-scale gantt rows after reset");
  await sleep(700);
  const state = await readBoard(page);
  logLines?.push(`reset: pan ${state.panDays}, zoom ${state.zoom}, window ${state.windowStart}..${state.windowEnd}`);
  return state;
}

async function main() {
  const logLines = [];

  // Declared before anything that can throw, so a boot, health or Chrome-launch failure
  // publishes the same readable artifact as a product red.
  const report = {
    contract: "cubi-gantt-pan-zoom-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testCodeSha: testedCodeSha,
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    gestureLog: logLines,
  };

  function writeReport() {
    stampWitnessReport(report, scenarios);
    report.finishedAt = new Date().toISOString();
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "gantt-pan-zoom-v26.json"), json);
    writeFileSync(join(evidenceDir, "gantt-pan-zoom-v26.json"), json);
  }

  /* CI runs this harness with CUBI_PREVIEW_URL unset and never starts a server of its own,
     so the target comes from the shared boot helper: attach when the environment names a
     preview, otherwise boot a managed one on a free port with its own temp database. */
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  report.baseUrl = baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "GET";
    const url = params.request?.url ?? "";
    if (method === "GET" || method === "HEAD" || !url.includes("/api/")) return;
    writeRequests.push({ method, url });
  });

  let rest = null;
  let scheduleBefore = null;
  let writesAtGestureStart = 0;
  const widthSteps = [];

  try {
    await scenario("00", "the seeded planner session reaches a day-scale Gantt whose axis carries both gestures", async () => {
      await setViewport(page, 1366, 768);
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
      const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
      if (!hasPersonas) {
        await page.evaluate(`fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`, { awaitPromise: true });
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
      await sleep(1600);
      await page.waitForSelector("#cp-gantt [data-gantt-activity-id]", "gantt rows");
      await page.click('[data-gantt-scale="day"]');
      await sleep(900);
      const state = await readBoard(page);
      assert(state.panRows.length >= 1, "the timescale drew no major-unit row to drag");
      assert(state.stretchRows.length === 1, "the timescale drew no minor-unit row to drag");
      assert(state.chartScrollWidth > state.chartClientWidth, `day scale leaves no horizontal range (${state.chartScrollWidth}/${state.chartClientWidth})`);
      assert(firstBar(state).task.visible, "no task bar is drawn to measure against the window");
      await capture(page, "00-day-scale-rest-en-1366");
      return {
        scaleMode: state.scaleMode,
        panDays: state.panDays,
        zoom: state.zoom,
        windowDays: state.windowDays,
        ticks: state.tickDates.length,
        bars: state.barCount,
      };
    });

    rest = await readBoard(page);

    await scenario("01", "the board states its own window, and the two gestures sit on two different timescale rows", async () => {
      assert(rest.panDays === 0, `the board starts panned (${rest.panDays} days)`);
      assert(rest.zoom === 1, `the board starts stretched (${rest.zoom})`);
      assert(rest.panRows.every((row) => row.widthPx > 0) && rest.stretchRows.every((row) => row.widthPx > 0), "a gesture row has no rendered box");
      assert(rest.panRows[0].groupUnit === rest.panRows[0].unit, `the major row names itself ${rest.panRows[0].groupUnit} but carries the gesture ${rest.panRows[0].unit}`);
      assert(rest.windowDays > 0 && rest.windowStart < rest.windowEnd, `the board publishes no usable window (${rest.windowStart}..${rest.windowEnd})`);
      const identity = await page.evaluate(`(() => {
        const groups = [...document.querySelectorAll("#cp-gantt .cp-gantt-timescale-groups")];
        const ticks = document.querySelector("#cp-gantt .cp-gantt-timescale-ticks");
        return {
          groups: groups.length,
          groupsPan: groups.filter((row) => row.hasAttribute("data-gantt-axis-pan")).length,
          groupsStretch: groups.filter((row) => row.hasAttribute("data-gantt-axis-stretch")).length,
          ticksStretch: ticks ? ticks.hasAttribute("data-gantt-axis-stretch") : false,
          ticksPan: ticks ? ticks.hasAttribute("data-gantt-axis-pan") : false,
        };
      })()`);
      assert(identity.groups > 0 && identity.groupsPan === identity.groups, `a major-unit row carries no pan gesture: ${JSON.stringify(identity)}`);
      assert(identity.groupsStretch === 0, "the major-unit row also carries the width gesture");
      assert(identity.ticksStretch && !identity.ticksPan, `the minor-unit row does not carry the width gesture alone: ${JSON.stringify(identity)}`);
      // The window the board states is the window the axis prints, so every later
      // date claim in this file is checked against both, not against one of them.
      assert(dayDelta(rest.windowStart, rest.firstTick) >= 0 && dayDelta(rest.windowStart, rest.firstTick) <= 1, `the first tick ${rest.firstTick} does not sit at the window start ${rest.windowStart}`);
      assert(dayDelta(rest.lastTick, rest.windowEnd) >= 0 && dayDelta(rest.lastTick, rest.windowEnd) <= 1, `the last tick ${rest.lastTick} does not sit at the window end ${rest.windowEnd}`);
      return {
        panUnit: rest.panRows[0].unit,
        window: `${rest.windowStart}..${rest.windowEnd}`,
        firstTick: rest.firstTick,
        lastTick: rest.lastTick,
        ticks: rest.tickDates.length,
        contentWidthPx: rest.contentWidthPx,
        gestureRows: identity,
      };
    });

    await scenario("02", "the pointer turns into a hand over the major unit and into a width cursor over the minor one", async () => {
      const majors = rest.panRows.map((row) => `${row.unit}:${row.cursor}`);
      const minors = rest.stretchRows.map((row) => `${row.className.split(" ")[0]}:${row.cursor}`);
      const wrongMajor = rest.panRows.filter((row) => !["grab", "grabbing", "move", "all-scroll"].includes(row.cursor));
      assert(wrongMajor.length === 0, `the major-unit row does not offer a dragging cursor: ${majors.join(", ")}`);
      const wrongMinor = rest.stretchRows.filter((row) => !["ew-resize", "col-resize", "resize"].includes(row.cursor));
      assert(wrongMinor.length === 0, `the minor-unit row does not offer a widening cursor: ${minors.join(", ")}`);
      // Help's hand belongs to the major unit alone: the same sentence gives the minor
      // unit a different job, so the two rows must not offer the same affordance.
      assert(!rest.stretchRows.some((row) => ["grab", "grabbing"].includes(row.cursor)), "the minor-unit row also advertises itself as the pan handle");
      assert(!rest.panRows.some((row) => ["ew-resize", "col-resize"].includes(row.cursor)), "the major-unit row also advertises itself as the width handle");
      await capture(page, "01-cursor-hooks-en-1366");
      return { majors, minors };
    });

    await scenario("03", "holding the major unit and dragging right moves backward in time by the dragged days", async () => {
      writesAtGestureStart = writeRequests.length;
      scheduleBefore = await page.evaluate(`(async () => {
        const scopeResponse = await fetch("/api/projects/${PROJECT_ID}/p6/formula-columns");
        const scope = await scopeResponse.json();
        const response = await fetch("/api/v2/workspace/control-room/read", {
          headers: {
            "X-Tenant-Id": scope.scope.tenant_id,
            "X-Project-Id": "${PROJECT_ID}",
            "X-Project-Revision": String(scope.scope.project_revision),
          },
        });
        const payload = await response.json();
        const activities = (payload?.workspace?.activities ?? []).map((activity) => {
          const cells = activity.cells ?? {};
          return [
            activity.id,
            cells["activity.early_start"] ?? "",
            cells["activity.early_finish"] ?? "",
            cells["activity.status"] ?? "",
            cells["activity.total_float"] ?? "",
          ].join("~");
        }).sort();
        return { status: response.status, revision: scope.scope.project_revision, rows: activities.join("|") };
      })()`, { awaitPromise: true });
      assert(scheduleBefore?.status === 200, `the schedule read returned ${scheduleBefore?.status}`);

      const before = await readBoard(page);
      const drag = await dragAxis(page, "[data-gantt-axis-pan]", 200);
      const after = await readBoard(page);
      const expectedDays = -Math.round((drag.travelled / drag.width) * before.windowDays);
      logLines.push(`right drag: row ${drag.width}px, travelled ${drag.travelled}px over ${before.windowDays} days, expected ${signed(expectedDays)} days`);
      assert(after.panDays < 0, `dragging the major unit right did not go back in time (pan ${after.panDays})`);
      assert(after.panDays === expectedDays, `the drawn window moved ${after.panDays} days, the drag measures ${expectedDays}`);
      assert(dayDelta(before.windowStart, after.windowStart) === after.panDays, `the window start moved ${dayDelta(before.windowStart, after.windowStart)} days for a ${after.panDays}-day pan`);
      assert(dayDelta(before.windowEnd, after.windowEnd) === after.panDays, `the window end moved ${dayDelta(before.windowEnd, after.windowEnd)} days for a ${after.panDays}-day pan`);
      assert(after.windowDays === before.windowDays, `the pan changed the length of the window (${before.windowDays} -> ${after.windowDays})`);
      assert(after.tickDates.length === before.tickDates.length, `the pan changed the number of printed dates (${before.tickDates.length} -> ${after.tickDates.length})`);
      const offAxis = before.tickDates
        .map((date, index) => dayDelta(date, after.tickDates[index] ?? date))
        .filter((shift) => shift !== after.panDays);
      assert(offAxis.length === 0, `${offAxis.length} printed dates did not move by the pan (${signed(after.panDays)})`);
      assert(after.scaleMode === before.scaleMode, `the pan changed the toolbar scale to ${after.scaleMode}`);
      assert(after.contentWidthPx === before.contentWidthPx, `the pan also changed the width to ${after.contentWidthPx}px`);
      await capture(page, "02-drag-right-backward-en-1366");
      return {
        draggedPx: drag.dx,
        rowWidthPx: drag.width,
        panDays: after.panDays,
        window: `${before.windowStart}..${before.windowEnd} -> ${after.windowStart}..${after.windowEnd}`,
        shiftedTicks: after.tickDates.length,
        scaleMode: after.scaleMode,
      };
    });

    await scenario("04", "the bars slide with the dates instead of being re-derived, and clip at the new edge", async () => {
      const before = await readBoard(page);
      const subject = firstBar(before);
      const drag = await dragAxis(page, "[data-gantt-axis-pan]", 200);
      const after = await readBoard(page);
      const expectedShift = (Math.abs(after.panDays - before.panDays) / before.windowDays) * 100;
      const moved = percentOf(after.bars[subject.id].task, "left") - percentOf(before.bars[subject.id].task, "left");
      logLines.push(`bar ${subject.id}: ${before.bars[subject.id].task.left} + ${expectedShift.toFixed(2)} -> ${after.bars[subject.id].task.left} (${moved.toFixed(2)}%)`);
      assert(Math.abs(moved - expectedShift) < 0.6, `the bar moved ${moved.toFixed(2)}% for a window change that measures ${expectedShift.toFixed(2)}%`);
      assert(after.bars[subject.id].task.widthPx > 0, `the dragged window made the bar disappear (${after.bars[subject.id].task.width})`);
      // The progress layer rides its task bar: same span, same dates, so a window
      // move must displace both by the same percentage and must not retime either.
      if (after.bars[subject.id].progress && before.bars[subject.id].progress) {
        const progressMoved = percentOf(after.bars[subject.id].progress, "left") - percentOf(before.bars[subject.id].progress, "left");
        assert(Math.abs(progressMoved - expectedShift) < 0.6, `the progress layer moved ${progressMoved.toFixed(2)}% while its task bar moved ${moved.toFixed(2)}%`);
      }
      // A pan changes which window a bar is drawn in, never how long the bar is, so any
      // bar that is still fully inside the window before and after keeps its width to
      // the stated percentage. Bars the new window cuts off are excluded: there the
      // clip, not the schedule, decides the drawn width.
      const kept = Object.entries(after.bars).filter(([id, box]) => {
        const was = before.bars[id]?.task;
        const now = box.task;
        if (!was?.visible || !now?.visible) return false;
        if (percentOf(now, "left") + percentOf(now, "width") > 100.001) return false;
        return percentOf(was, "left") + percentOf(was, "width") <= 100.001;
      });
      assert(kept.length > 0, "the panned window left no bar fully inside it, so the span claim has no subject");
      for (const [id, box] of kept) {
        assert(box.task.width === before.bars[id].task.width, `${id}: the pan changed the bar's drawn span ${before.bars[id].task.width} -> ${box.task.width}`);
      }
      await capture(page, "03-bars-slide-with-window-en-1366");
      return {
        activity: subject.id,
        expectedShiftPercent: +expectedShift.toFixed(2),
        movedPercent: +moved.toFixed(2),
        before: before.bars[subject.id].task,
        after: after.bars[subject.id].task,
        unclippedBarsHoldingTheirSpan: kept.length,
        panDays: after.panDays,
      };
    });

    await scenario("05", "holding the major unit and dragging left moves forward in time", async () => {
      await resetView(page, logLines);
      const before = await readBoard(page);
      const drag = await dragAxis(page, "[data-gantt-axis-pan]", -260);
      const after = await readBoard(page);
      const expectedDays = -Math.round((drag.travelled / drag.width) * before.windowDays);
      assert(after.panDays > 0, `dragging the major unit left did not go forward in time (pan ${after.panDays})`);
      assert(after.panDays === expectedDays, `the drawn window moved ${after.panDays} days, the drag measures ${expectedDays}`);
      assert(dayDelta(before.windowStart, after.windowStart) === after.panDays, `the window start moved ${dayDelta(before.windowStart, after.windowStart)} days for a ${after.panDays}-day pan`);
      assert(after.tickDates.every((date, index) => dayDelta(before.tickDates[index] ?? date, date) === after.panDays), "some printed dates did not move forward with the window");
      assert(after.windowDays === before.windowDays, `the pan changed the length of the window (${before.windowDays} -> ${after.windowDays})`);
      await capture(page, "04-drag-left-forward-en-1366");
      return {
        draggedPx: drag.dx,
        rowWidthPx: drag.width,
        panDays: after.panDays,
        window: `${before.windowStart}..${before.windowEnd} -> ${after.windowStart}..${after.windowEnd}`,
      };
    });

    await scenario("06", "a plain click holds the major unit and pans nothing", async () => {
      await resetView(page, logLines);
      const before = await readBoard(page);
      const point = await pointOn(page, "[data-gantt-axis-pan]", 1);
      assert(point, "the major-unit row is not on screen to click");
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: point.x, y: point.y, button: "none", buttons: 0 });
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: point.x, y: point.y, button: "left", buttons: 1, clickCount: 1 });
      await sleep(200);
      const dragging = await page.evaluate('document.querySelector("#cp-gantt .cp-gantt-board")?.getAttribute("data-gantt-axis-drag") ?? null');
      assert(dragging === "pan", "pressing the major-unit row does not report a pan gesture on the board");
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x, y: point.y, button: "left", buttons: 0, clickCount: 1 });
      await sleep(600);
      const after = await readBoard(page);
      assert(after.panDays === before.panDays, `a click without movement panned the window to ${after.panDays}`);
      assert(after.zoom === before.zoom, `a click without movement stretched the area to ${after.zoom}`);
      return { clickedAt: { x: point.x, y: point.y }, panDays: after.panDays, zoom: after.zoom, draggingWhilePressed: dragging };
    });

    await scenario("07", "holding the minor unit and dragging right expands the area without moving a single printed date", async () => {
      await resetView(page, logLines);
      const before = await readBoard(page);
      const drag = await dragAxis(page, "[data-gantt-axis-stretch]", 240);
      const after = await readBoard(page);
      const expectedZoom = Math.round(1 + 240 / drag.width * 20) / 20;
      logLines.push(`stretch: row ${drag.width}px, zoom ${before.zoom} -> ${after.zoom} (pointer model ${expectedZoom}), width ${before.contentWidthPx} -> ${after.contentWidthPx}`);
      assert(after.zoom > before.zoom, `dragging the minor unit right did not expand the area (zoom ${after.zoom})`);
      assert(after.contentWidthPx === Math.round(before.contentWidthPx * (after.zoom / before.zoom)), `the width did not scale with the gesture (${before.contentWidthPx}px -> ${after.contentWidthPx}px at zoom ${after.zoom})`);
      assert(after.axisWidthPx > before.axisWidthPx, `the rendered axis did not grow (${before.axisWidthPx}px -> ${after.axisWidthPx}px)`);
      assert(after.chartScrollWidth > before.chartScrollWidth, `the scrolled range did not grow (${before.chartScrollWidth} -> ${after.chartScrollWidth})`);
      assert(after.tickDates.join(",") === before.tickDates.join(","), "the stretch moved the printed dates, which belongs to the other gesture");
      assert(after.windowStart === before.windowStart && after.windowEnd === before.windowEnd, `the stretch moved the window to ${after.windowStart}..${after.windowEnd}`);
      assert(after.panDays === before.panDays, `the stretch also panned to ${after.panDays}`);
      assert(after.scaleMode === before.scaleMode, `the stretch changed the toolbar scale to ${after.scaleMode}`);
      const shifted = Object.entries(after.bars).filter(([id, box]) => box.task?.visible && percentOf(box.task, "left") !== percentOf(before.bars[id]?.task, "left"));
      assert(shifted.length === 0, `the stretch moved ${shifted.length} bars, which is the pan's job`);
      widthSteps.push({ step: "expand-240", zoom: after.zoom, contentWidthPx: after.contentWidthPx });
      await capture(page, "05-drag-right-expand-en-1366");
      return {
        draggedPx: drag.dx,
        zoom: `${before.zoom} -> ${after.zoom}`,
        contentWidthPx: `${before.contentWidthPx} -> ${after.contentWidthPx}`,
        axisWidthPx: `${before.axisWidthPx} -> ${after.axisWidthPx}`,
        ticksUnchanged: after.tickDates.length,
      };
    });

    await scenario("08", "the minor-unit drag is continuous pixel fit, not a sixth zoom level", async () => {
      const restOf = new Map();
      const offLadder = [];
      for (const scale of ["day", "week", "month", "quarter", "year"]) {
        await resetView(page, logLines);
        await page.click(`[data-gantt-scale="${scale}"]`);
        await sleep(700);
        const wide = await readBoard(page);
        restOf.set(scale, wide.contentWidthPx);
        await dragAxis(page, "[data-gantt-axis-stretch]", 120);
        await sleep(200);
        const stretched = await readBoard(page);
        widthSteps.push({ scale, restWidthPx: wide.contentWidthPx, stretchWidthPx: stretched.contentWidthPx, zoom: stretched.zoom });
        const documented = [...restOf.values()];
        if (!documented.includes(stretched.contentWidthPx)) offLadder.push(stretched.contentWidthPx);
        logLines.push(`${scale}: ${wide.contentWidthPx}px -> ${stretched.contentWidthPx}px at zoom ${stretched.zoom}`);
        assert(stretched.contentWidthPx > wide.contentWidthPx, `${scale}: the same drag did not expand the area (${wide.contentWidthPx}px -> ${stretched.contentWidthPx}px)`);
        assert(stretched.zoom > 1, `${scale}: the gesture left no stretch on the board (zoom ${stretched.zoom})`);
        assert(stretched.scaleMode === scale, `${scale}: the gesture switched the toolbar scale to ${stretched.scaleMode}`);
        assert(stretched.windowStart === wide.windowStart && stretched.windowEnd === wide.windowEnd, `${scale}: the stretch moved the window`);
        assert(stretched.tickDates.join(",") === wide.tickDates.join(","), `${scale}: the stretch moved the printed dates`);
      }
      const distinct = new Set(widthSteps.map((entry) => entry.stretchWidthPx));
      assert(distinct.size >= 4, `the five scales gave ${distinct.size} distinct widths (${[...distinct].join(", ")}), which is a ladder, not a drag`);
      // Landing back on one of the five documented widths would mean the gesture picks a
      // preset rather than following the pointer. Measured across five scales, most of the
      // stops have to fall between them.
      assert(offLadder.length >= 3, `only ${offLadder.length} of five stretches fell off the documented scale widths: ${JSON.stringify({ offLadder, documented: [...restOf.values()] })}`);
      return { documentedWidths: Object.fromEntries(restOf), steps: widthSteps, offLadder };
    });

    await scenario("09", "dragging the minor unit left contracts the area and a wild drag stops at the bound", async () => {
      await resetView(page, logLines);
      const before = await readBoard(page);
      const drag = await dragAxis(page, "[data-gantt-axis-stretch]", -300);
      const mid = await readBoard(page);
      logLines.push(`contract: width ${before.contentWidthPx} -> ${mid.contentWidthPx}px at zoom ${mid.zoom} (row ${drag.width}px)`);
      assert(mid.zoom < before.zoom, `dragging the minor unit left did not contract the area (zoom ${mid.zoom})`);
      assert(mid.contentWidthPx < before.contentWidthPx, `the rendered area did not shrink (${before.contentWidthPx}px -> ${mid.contentWidthPx}px)`);
      assert(mid.tickDates.join(",") === before.tickDates.join(","), "contracting moved the printed dates");
      await capture(page, "06-drag-left-contract-en-1366");

      const far = await readBoard(page);
      await dragAxis(page, "[data-gantt-axis-stretch]", -4000);
      const clamped = await readBoard(page);
      const ratio = clamped.contentWidthPx / far.contentWidthPx;
      logLines.push(`wild contract: zoom ${far.zoom} -> ${clamped.zoom}, width ${far.contentWidthPx}px -> ${clamped.contentWidthPx}px`);
      assert(clamped.zoom < far.zoom, `the wild drag did not contract further than the measured one (${clamped.zoom})`);
      assert(Number.isFinite(clamped.zoom) && clamped.zoom >= 0.5, `the wild drag took the area below its lower bound (${clamped.zoom})`);
      assert(clamped.zoom === 0.5, `the wild drag stopped at ${clamped.zoom} rather than at the documented lower bound 0.5`);
      assert(clamped.contentWidthPx >= 520, `the wild drag collapsed the area to ${clamped.contentWidthPx}px, below the narrowest documented scale`);
      assert(Math.abs(ratio - clamped.zoom / far.zoom) < 0.02, `the width ${clamped.contentWidthPx}px does not follow the clamped zoom ${clamped.zoom}`);
      assert(clamped.tickDates.join(",") === before.tickDates.join(","), "the wild drag moved the printed dates, which belongs to the other gesture");
      assert(clamped.pageOverflow <= 1, `the contracted chart overflows the page by ${clamped.pageOverflow}px`);
      // Past the bound the board stops shrinking, so a second wild drag cannot empty the chart.
      await dragAxis(page, "[data-gantt-axis-stretch]", -4000);
      const saturated = await readBoard(page);
      logLines.push(`second wild contract: zoom stays ${saturated.zoom}, width stays ${saturated.contentWidthPx}px`);
      assert(saturated.zoom === clamped.zoom, `a second wild drag moved past the bound to ${saturated.zoom}`);
      assert(saturated.contentWidthPx === clamped.contentWidthPx, `a second wild drag changed the width again to ${saturated.contentWidthPx}px`);
      assert(saturated.tickDates.length > 0 && saturated.barCount > 0, "the saturated area draws no dates or bars");
      await capture(page, "06-drag-left-contract-en-1366");
      return {
        zoom: `${before.zoom} -> ${mid.zoom} -> ${clamped.zoom} -> ${saturated.zoom}`,
        contentWidthPx: `${before.contentWidthPx} -> ${mid.contentWidthPx} -> ${clamped.contentWidthPx}`,
        pageOverflow: saturated.pageOverflow,
      };
    });

    await scenario("10", "a wild drag of the major unit keeps following the pointer and leaves a valid window", async () => {
      await resetView(page, logLines);
      const before = await readBoard(page);
      // Deliberately off the row and off the window: the listeners belong to the
      // workspace container, so the gesture has to keep following the pointer.
      await wildDragAxis(page, "[data-gantt-axis-pan]", 900, -700);
      const far = await readBoard(page);
      logLines.push(`wild pan right: ${before.panDays} -> ${far.panDays}, window ${far.windowStart}..${far.windowEnd}`);
      assert(far.panDays < before.panDays, `the wild right drag did not keep going back in time (${far.panDays})`);
      assert(far.windowDays === before.windowDays, `the wild drag changed the length of the window (${before.windowDays} -> ${far.windowDays})`);
      assert(far.scaleMode === before.scaleMode, `the wild drag changed the toolbar scale to ${far.scaleMode}`);
      const back = await wildDragAxis(page, "[data-gantt-axis-pan]", -2000, 900);
      const saturating = await readBoard(page);
      logLines.push(`wild pan left from ${back.x},${back.y}: ${far.panDays} -> ${saturating.panDays}`);
      assert(saturating.panDays > far.panDays, `the wild left drag did not reverse the window (${saturating.panDays})`);
      assert(Number.isFinite(saturating.panDays) && Math.abs(saturating.panDays) <= 3650, `the pan escaped its bound (${saturating.panDays} days)`);
      assert(saturating.tickDates.length > 0, "the saturated window printed no dates at all");
      assert(saturating.tickDates.every((date) => !Number.isNaN(Date.parse(`${date}T00:00:00Z`))), "the saturated window printed unparseable dates");
      assert(saturating.contentWidthPx === before.contentWidthPx, `the pan gestures also stretched the width to ${saturating.contentWidthPx}px`);
      assert(saturating.pageOverflow <= 1, `the panned chart overflows the page by ${saturating.pageOverflow}px`);
      await capture(page, "07-wild-drag-bound-en-1366");
      return {
        panDays: `${before.panDays} -> ${far.panDays} -> ${saturating.panDays}`,
        window: `${far.windowStart}..${far.windowEnd}`,
        ticks: saturating.tickDates.length,
        contentWidthPx: saturating.contentWidthPx,
      };
    });

    await scenario("11", "the gesture windows wrote nothing and changed no stored schedule cell", async () => {
      const offenders = writeRequests.slice(writesAtGestureStart);
      const after = await page.evaluate(`(async () => {
        const scopeResponse = await fetch("/api/projects/${PROJECT_ID}/p6/formula-columns");
        const scope = await scopeResponse.json();
        const response = await fetch("/api/v2/workspace/control-room/read", {
          headers: {
            "X-Tenant-Id": scope.scope.tenant_id,
            "X-Project-Id": "${PROJECT_ID}",
            "X-Project-Revision": String(scope.scope.project_revision),
          },
        });
        const payload = await response.json();
        const activities = (payload?.workspace?.activities ?? []).map((activity) => {
          const cells = activity.cells ?? {};
          return [
            activity.id,
            cells["activity.early_start"] ?? "",
            cells["activity.early_finish"] ?? "",
            cells["activity.status"] ?? "",
            cells["activity.total_float"] ?? "",
          ].join("~");
        }).sort();
        return { status: response.status, revision: scope.scope.project_revision, rows: activities.join("|") };
      })()`, { awaitPromise: true });
      assert(after?.status === 200, `the schedule re-read returned ${after?.status}`);
      assert(after.rows === scheduleBefore.rows, "a timescale drag changed the schedule the server holds");
      assert(after.revision === scheduleBefore.revision, `the project revision moved ${scheduleBefore.revision} -> ${after.revision}`);
      // Named rather than folded together: a layout save would mean the gesture persists,
      // and any other write would mean it reaches a record. The project-open handshake of the
      // session is not part of this window at all — writesAtGestureStart is read after login.
      const layoutWrites = offenders.filter((entry) => /\/p6\/layouts\//.test(entry.url));
      const isOpenHandshake = offenders.filter((entry) => /\/api\/projects\/[^/]+\/open$/.test(entry.url));
      const other = offenders.filter((entry) => !layoutWrites.includes(entry) && !isOpenHandshake.includes(entry));
      assert(layoutWrites.length === 0, `a gesture saved a layout: ${JSON.stringify(layoutWrites)}`);
      assert(other.length === 0, `the gesture windows wrote ${other.length} requests: ${JSON.stringify(other.slice(0, 6))}`);
      return {
        writesRecorded: writeRequests.length,
        writesInGestureWindows: offenders.length,
        layoutWrites: layoutWrites.length,
        openHandshakes: isOpenHandshake.map((entry) => `${entry.method} ${entry.url}`),
        otherWrites: other,
        revision: after.revision,
        activities: after.rows.split("|").length,
      };
    });

    await scenario("12", "a reload returns the window Help's data implies, and the gestures carry no layout write", async () => {
      const panned = await readBoard(page);
      assert(panned.panDays !== 0, `the reload is meant to undo a gesture, but nothing is panned (${panned.panDays})`);
      const writesBeforeReload = writeRequests.length;
      await page.reload("#cp-gantt [data-gantt-activity-id]", "reload after panning the timescale");
      await sleep(1400);
      await page.click('[data-gantt-scale="day"]');
      await page.waitForSelector("#cp-gantt [data-gantt-activity-id]", "day-scale gantt rows after reload");
      await sleep(800);
      const reloaded = await readBoard(page);
      assert(reloaded.panDays === 0, `the reload restored a pan of ${reloaded.panDays} days, which no layout write was issued for`);
      assert(reloaded.zoom === 1, `the reload restored a stretch of ${reloaded.zoom}, which no layout write was issued for`);
      assert(reloaded.windowStart === rest.windowStart && reloaded.windowEnd === rest.windowEnd, `the reloaded window ${reloaded.windowStart}..${reloaded.windowEnd} is not the data-anchored one ${rest.windowStart}..${rest.windowEnd}`);
      assert(reloaded.contentWidthPx === rest.contentWidthPx, `the reloaded width ${reloaded.contentWidthPx}px is not the day-scale width ${rest.contentWidthPx}px`);
      const reloadWrites = writeRequests.slice(writesBeforeReload).filter((entry) => !/\/api\/projects\/[^/]+\/open$/.test(entry.url));
      assert(reloadWrites.length === 0, `returning from a gesture wrote ${JSON.stringify(reloadWrites.slice(0, 6))}`);
      const subject = firstBar(reloaded);
      const restSubject = firstBar(rest);
      assert(subject.id === restSubject.id, "the reloaded board draws a different activity first");
      assert(subject.task.left === restSubject.task.left && subject.task.width === restSubject.task.width, `the reloaded bar box ${subject.task.left}/${subject.task.width} is not the rest one ${restSubject.task.left}/${restSubject.task.width}`);
      await capture(page, "08-reload-anchored-window-en-1366");
      return {
        beforeReload: `${panned.windowStart}..${panned.windowEnd} at pan ${panned.panDays}`,
        afterReload: `${reloaded.windowStart}..${reloaded.windowEnd} at pan ${reloaded.panDays}`,
        zoom: reloaded.zoom,
        writesAfterReload: reloadWrites,
        openHandshakeAfterReload: writeRequests.length - writesBeforeReload - reloadWrites.length,
      };
    });

    await scenario("13", "in the Persian RTL cell the hand still means the same gesture", async () => {
      await setLanguage(page, "fa");
      await page.waitForSelector("#cp-gantt [data-gantt-activity-id]", "gantt rows in fa");
      await page.click('[data-gantt-scale="day"]');
      await sleep(900);
      const before = await readBoard(page);
      assert(before.dir === "rtl", `the fa cell is not rendered right-to-left (dir ${before.dir})`);
      const wrongCursor = before.panRows.filter((row) => !["grab", "grabbing", "move", "all-scroll"].includes(row.cursor));
      assert(wrongCursor.length === 0, `the major-unit row lost its dragging cursor in RTL: ${before.panRows.map((row) => `${row.unit}:${row.cursor}`).join(", ")}`);
      const drag = await dragAxis(page, "[data-gantt-axis-pan]", 200);
      const after = await readBoard(page);
      const expectedDays = -Math.round((drag.travelled / drag.width) * before.windowDays);
      logLines.push(`rtl right drag: row ${drag.width}px, travelled ${drag.travelled}px over ${before.windowDays} days, expected ${signed(expectedDays)} days`);
      assert(after.panDays < 0, `in RTL a rightward drag did not go back in time (pan ${after.panDays})`);
      assert(after.panDays === expectedDays, `in RTL the window moved ${after.panDays} days, the drag measures ${expectedDays}`);
      assert(after.tickDates.every((date, index) => dayDelta(before.tickDates[index] ?? date, date) === after.panDays), "in RTL some printed dates did not move with the window");
      assert(after.pageOverflow <= 1, `the RTL panned chart overflows the page by ${after.pageOverflow}px`);
      await capture(page, "09-drag-right-backward-fa-1366");

      const minor = await dragAxis(page, "[data-gantt-axis-stretch]", 240);
      const stretched = await readBoard(page);
      assert(stretched.zoom > after.zoom, `in RTL the minor-unit drag did not expand the area (zoom ${stretched.zoom})`);
      assert(stretched.tickDates.join(",") === after.tickDates.join(","), "in RTL the stretch moved the printed dates");
      assert(stretched.pageOverflow <= 1, `the RTL stretched chart overflows the page by ${stretched.pageOverflow}px`);
      await capture(page, "10-expand-in-rtl-fa-1366");
      await setLanguage(page, "en");
      return {
        dir: before.dir,
        draggedPx: drag.dx,
        rowWidthPx: minor.width,
        panDays: after.panDays,
        window: `${before.windowStart}..${before.windowEnd} -> ${after.windowStart}..${after.windowEnd}`,
        zoom: `${after.zoom} -> ${stretched.zoom}`,
        contentWidthPx: `${after.contentWidthPx} -> ${stretched.contentWidthPx}`,
      };
    });

    await scenario("14", "the whole gesture walk raised no exception, console error or HTTP 5xx", () => {
      assert(exceptions.length === 0, `runtime exceptions: ${exceptions.slice(0, 3).join(" | ")}`);
      assert(consoleErrors.length === 0, `console errors: ${consoleErrors.slice(0, 3).join(" | ")}`);
      assert(apiFailures.length === 0, `HTTP 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
      return { exceptions: 0, consoleErrors: 0, apiFailures: 0, gestures: logLines.length };
    });

    writeReport();
    log(`\n${scenarioErrors.length === 0 ? "PASS" : "FAIL"} gantt-pan-zoom-v26: ${report.passed} passed / ${report.failed} failed of ${scenarios.length} scenarios at ${testedCodeSha}`);
    if (scenarioErrors.length) throw scenarioErrors[0];
  } catch (error) {
    if (!report.finishedAt) writeReport();
    throw error;
  } finally {
    if (witness) await witness.stop();
    page.cdp.close();
    await chrome.stop();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
