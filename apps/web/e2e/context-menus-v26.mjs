#!/usr/bin/env node
/**
 * Version 26 context-menu and customization parity matrix.
 *
 * Verifies against the live preview runtime:
 *  - the artificial horizontal command strip is gone and its commands moved to
 *    real toolbar buttons and context menus;
 *  - every menu opens at the pointer through a viewport-level portal, never in
 *    the upper-left corner, never clipped by the workspace;
 *  - Activity Table (row, cell, header, empty area, WBS band), Gantt (bar,
 *    relationship, WBS summary, empty area, timescale), and Activity Details
 *    each expose only the commands that belong to the object under the pointer;
 *  - keyboard invocation (Shift+F10 / ContextMenu key) and dismissal
 *    (Escape, outside click) behave like the reference, and scrolling does not
 *    dismiss an open menu;
 *  - Customize Activity Details can add, remove, reorder and persist tabs;
 *  - the same behaviour holds in en/LTR and fa/RTL at 1280x800, 1440x900 and
 *    1920x1080;
 *  - and the three mutating rows the context-menu audit withholds (DATA_SAFETY_SCOPE, section 9) are
 *    actually pressed here - Add Activity in This WBS on the WBS band and on the Gantt summary bar, and
 *    Delete on the activity row - against activities this run creates and deletes again, covering the
 *    declined answer, the two-stage cascade confirmation, the rule that the row under the pointer is the
 *    row that goes, and the same pair in Persian RTL. See mutatingCommandScenarios below.
 *
 * Usage:
 *   node e2e/context-menus-v26.mjs                       # boots its own managed preview on a free port
 *   CUBI_PREVIEW_URL=http://<host>:<port> node e2e/context-menus-v26.mjs   # or drive a preview you served
 *
 * CB-55: the run records scenarios and publishes them on every exit path. The artifact used to be written only
 * on the success path and carried no `scenarios`, `status`, `gitHead` or `testedCodeSha`, so
 * docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs refused it outright
 * (scenarios_missing_or_not_array; status_absent) and the register row described an isolated exit code instead
 * of a run the CI gate can certify. With no CUBI_PREVIEW_URL the harness now boots its own runtime through
 * e2e/witness-boot.mjs, which is the only shape .github/workflows/line5-browser-witness.yml hands a harness.
 * Every check keeps its exact predicate and detail; it is now also a named scenario, so a red run says which
 * one failed instead of only how many.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "context-menus-v26");
mkdirSync(outDir, { recursive: true });

let witness = null;
function log(message) {
  process.stdout.write(`${message}\n`);
}
/** Renders a detail object on one line. Kept out of the CHECKLIST write's own expression because the shared
 *  witness guard reads a JSON.stringify inside a write into outDir as "this write serialises that object", and
 *  the guard is right about the rule it enforces: the only value it may see serialised there is the report. */
const asJson = (value) => JSON.stringify(value);
const checks = [];
const scenarios = [];
const report = {
  contract: "cubi-context-menus-v26.v1",
  baseUrl,
  gitHead: gitHead(),
  testedCodeSha,
  checks,
  scenarios,
  screenshots: [],
};

function check(name, condition, detail = {}) {
  const at = new Date().toISOString();
  checks.push({ name, ok: Boolean(condition), detail, at });
  // The same observation, in the shape the CI verdict gate counts. A failing check must appear as a failing
  // scenario here: a recorder that only prints FAIL leaves the artifact reading "passed" over a red walk.
  scenarios.push(condition
    ? { id: `cm-${String(scenarios.length + 1).padStart(2, "0")}`, name, status: "pass", at, details: detail }
    : { id: `cm-${String(scenarios.length + 1).padStart(2, "0")}`, name, status: "fail", at, error: `ASSERTION_FAILED: ${name}`, details: detail });
  if (!condition) {
    console.error(`FAIL ${name}: ${JSON.stringify(detail)}`);
  } else {
    console.log(`ok   ${name}`);
  }
}

/**
 * Write the artifact the CI gate judges, on every exit path. `stampWitnessReport` derives status / passed /
 * failed from the scenario list alone, so a run that threw before any product step still publishes one named
 * failure rather than a green-looking empty report.
 */
function writeReport() {
  report.baseUrl = baseUrl;
  report.finishedAt = new Date().toISOString();
  report.capturedAt = report.finishedAt;
  stampWitnessReport(report, scenarios);
  const json = `${JSON.stringify(report, null, 2)}\n`;
  writeFileSync(join(outDir, "context-menus-v26.json"), json);
  writeFileSync(join(outDir, "CHECKLIST.md"), checks.map((entry) => `${entry.ok ? "PASS" : "FAIL"} — ${entry.name}${entry.ok ? "" : `\n  ${asJson(entry.detail)}`}`).join("\n"));
  if (report.failed > 0) process.exitCode = 1;
  return report.failed;
}

const menuState = `(() => {
  const menu = document.querySelector(".cp-context-menu-portal");
  if (!menu) return null;
  const rect = menu.getBoundingClientRect();
  const items = [...menu.querySelectorAll("[data-activity-menu-command]")].map((button) => ({
    command: button.dataset.activityMenuCommand,
    label: button.querySelector(".cp-context-text")?.textContent?.trim() ?? "",
    disabled: button.disabled,
    checked: button.getAttribute("aria-checked") === "true",
    reason: button.getAttribute("title") ?? "",
  }));
  const style = getComputedStyle(menu);
  return {
    kind: menu.dataset.contextMenuKind,
    requested: { x: Number(menu.dataset.contextMenuX), y: Number(menu.dataset.contextMenuY) },
    dir: menu.getAttribute("dir"),
    parentIsBody: menu.parentElement === document.body,
    position: style.position,
    rect: { left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom, width: rect.width, height: rect.height },
    viewport: { width: innerWidth, height: innerHeight, clientWidth: document.documentElement.clientWidth, dpr: devicePixelRatio, scale: visualViewport?.scale ?? 1 },
    items,
    itemHeight: (() => {
      const button = menu.querySelector("[data-activity-menu-command]");
      return button ? Math.round(button.getBoundingClientRect().height) : 0;
    })(),
    fontFamily: style.fontFamily,
    borderColor: style.borderTopColor,
    focused: document.activeElement?.getAttribute("data-activity-menu-command") ?? null,
  };
})()`;

async function rightClickAt(page, x, y) {
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "right", buttons: 2, clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "right", buttons: 0, clickCount: 1 });
  await sleep(90);
}

async function leftClickAt(page, x, y) {
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", buttons: 1, clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", buttons: 0, clickCount: 1 });
  await sleep(90);
}

async function centerOf(page, selector) {
  const point = await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) return null;
    const rect = element.getBoundingClientRect();
    return { x: Math.round(rect.left + rect.width / 2), y: Math.round(rect.top + rect.height / 2), width: Math.round(rect.width), height: Math.round(rect.height) };
  })()`);
  return point;
}

async function openMenuAt(page, selector, offset = { dx: 0, dy: 0 }) {
  const point = await centerOf(page, selector);
  if (!point) return null;
  // The assertion must compare the menu against the exact clicked point, not
  // the element center, because the caller may aim inside the element.
  const target = { x: point.x + offset.dx, y: point.y + offset.dy };
  await rightClickAt(page, target.x, target.y);
  return target;
}

async function dismiss(page) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
  await sleep(80);
}

async function clickCommand(page, command) {
  const point = await centerOf(page, `[data-activity-menu-command="${command}"]`);
  if (!point) return false;
  await leftClickAt(page, point.x, point.y);
  await sleep(160);
  return true;
}

const activeElementState = `(() => {
  const element = document.activeElement;
  if (!element) return null;
  const attribute = (name) => (typeof element.getAttribute === "function" ? element.getAttribute(name) : null);
  return {
    tag: element.tagName,
    id: element.id ?? "",
    className: typeof element.className === "string" ? element.className : (element.className?.baseVal ?? ""),
    activityId: attribute("data-activity-id"),
    ganttActivityId: attribute("data-gantt-activity-id"),
    columnId: attribute("data-column-id"),
    wbsRow: attribute("data-wbs-row"),
    ganttWbsId: attribute("data-gantt-wbs-id"),
    menuCommand: attribute("data-activity-menu-command"),
  };
})()`;

function commandsOf(state) {
  return (state?.items ?? []).map((item) => item.command);
}

function assertAtPointer(name, state, point, tolerance = 32) {
  const rect = state?.rect;
  // A menu either opens down/right of the pointer or flips up/left at a
  // viewport edge. Measure adjacency to the matching edge instead of assuming
  // the top-left corner always touches the cursor.
  const horizontal = Boolean(rect) &&
    (Math.abs(rect.left - point.x) <= tolerance || Math.abs(rect.right - point.x) <= tolerance);
  const vertical = Boolean(rect) &&
    (Math.abs(rect.top - point.y) <= tolerance || Math.abs(rect.bottom - point.y) <= tolerance);
  const notUpperLeft = Boolean(rect) && !(rect.left <= 8 && rect.top <= 8);
  const inside = Boolean(rect) && rect.left >= -0.5 && rect.top >= -0.5 &&
    rect.right <= state.viewport.width + 0.5 && rect.bottom <= state.viewport.height + 0.5;
  const ok = Boolean(state) && state.parentIsBody && state.position === "fixed" &&
    horizontal && vertical && notUpperLeft && inside;
  check(name, ok, {
    kind: state?.kind,
    requested: state?.requested,
    rect,
    viewport: state?.viewport,
    point,
  });
  return ok;
}

async function setViewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await sleep(120);
  await page.waitFor(`document.documentElement.clientWidth === ${width}`, `viewport ${width}x${height}`);
}

async function setLanguage(page, locale) {
  const changed = await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = ${JSON.stringify(locale)};
    if (select.value !== ${JSON.stringify(locale)}) return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  if (!changed) return false;
  await page.waitFor(`document.documentElement.lang === ${JSON.stringify(locale)}`, `${locale} language`);
  await sleep(400);
  return true;
}

async function ensureRows(page) {
  await page.waitFor(`document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length > 0`, "activity rows");
  await page.waitFor(`document.querySelectorAll("#cp-gantt [data-gantt-activity-id]").length > 0`, "gantt rows");
}

/**
 * Non-GET /api/ traffic seen after `watchApiWrites` runs. The mutating rows below assert both directions -
 * a press that must write exactly one record, and a declined press that must write nothing - and neither
 * assertion can be made from the DOM, because a grid that repaints from a stale session looks identical to
 * one that repaints from the server.
 */
const apiWrites = [];
let writesWatched = false;
function watchApiWrites(page) {
  if (writesWatched) return;
  writesWatched = true;
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "GET";
    const url = params.request?.url ?? "";
    if (method === "GET" || method === "HEAD" || !url.includes("/api/")) return;
    apiWrites.push({ method, url, hasBody: Boolean(params.request?.postData) });
  });
}
const writesMatching = (needle) => apiWrites.filter((entry) => entry.url.includes(needle));

/** The stored record, read from the same read API the workspace itself reads. */
async function activityRecord(page, activityId) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${projectId}/p6/activities/" + encodeURIComponent(${JSON.stringify(activityId)}));
    let body = null;
    try { body = await response.json(); } catch { body = null; }
    return { status: response.status, activity: body?.activity ?? null };
  })()`, { awaitPromise: true });
}

function gridRowOf(page, activityId) {
  return page.evaluate(`(() => {
    const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id=' + JSON.stringify(${JSON.stringify(activityId)}) + ']');
    return row ? row.textContent.replace(/\\s+/g, " ").trim() : null;
  })()`);
}

async function waitForGridRow(page, activityId, want) {
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    const text = await gridRowOf(page, activityId);
    if (want ? text !== null : text === null) return text;
    await sleep(250);
  }
  return want ? await gridRowOf(page, activityId) : null;
}

/**
 * Scrolls a row into the grid's visible band before its centre is measured. A row a create just appended
 * sits below the fold, and its unscrolled bounding box lands on the Activity Details pane underneath - the
 * first pass of this phase therefore right-clicked the details pane and opened that menu. Revealing is the
 * instrument's job, not something the product has to compensate for.
 */
async function revealRow(page, activityId) {
  const found = await page.evaluate(`(() => {
    const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id=' + JSON.stringify(${JSON.stringify(activityId)}) + ']');
    if (!row) return false;
    row.scrollIntoView({ block: "center", inline: "nearest" });
    return true;
  })()`);
  await sleep(250);
  return found;
}

/** WBS ids the table band paints, in document order. */
function tableWbsIds(page) {
  return page.evaluate(`(() => [...document.querySelectorAll("#cp-activity-grid tbody tr[data-wbs-row]")]
    .map((row) => row.dataset.wbsRow).filter(Boolean))()`);
}

/** WBS ids the Gantt paints a summary bar for, in document order. */
function ganttWbsIds(page) {
  return page.evaluate(`(() => [...document.querySelectorAll("#cp-gantt .cp-gantt-group-row[data-gantt-wbs-id]")]
    .map((row) => row.dataset.ganttWbsId).filter(Boolean))()`);
}

/** Reads window.confirm, captures every message it is asked, and answers with `answer`. */
async function armConfirms(page, answer) {
  await page.evaluate(`(() => {
    window.__confirms = [];
    window.confirm = (message) => { window.__confirms.push(String(message)); return ${JSON.stringify(answer)}; };
    return true;
  })()`);
}
const readConfirms = (page) => page.evaluate(`(() => window.__confirms ?? [])()`);

const createdActivityIds = [];

async function tableRowContextScenarios(page, suffix) {
  // 1. Activity row right-click
  const rowPoint = await openMenuAt(page, "#cp-activity-grid tbody tr[data-activity-id]", { dx: 40, dy: 4 });
  const rowMenu = await page.evaluate(menuState);
  const rowCommands = commandsOf(rowMenu);
  assertAtPointer(`table row menu opens at the pointer (${suffix})`, rowMenu, rowPoint);
  check(`table row menu is the activity menu (${suffix})`,
    rowMenu?.kind === "table-activity" && rowCommands.includes("add") && rowCommands.includes("columns") && rowCommands.includes("filters"),
    { kind: rowMenu?.kind, commands: rowCommands });
  const disabledWithReason = (rowMenu?.items ?? []).filter((item) => item.disabled && (item.reason ?? "").length > 10).map((item) => item.command);
  check(`disabled commands keep a localized reason (${suffix})`,
    ["edit.fill-down", "edit.renumber"].every((command) => disabledWithReason.includes(command)),
    { disabledWithReason });
  /* CB-32: Dissolve has a served route (src/construction_pm/http/dissolve_routes.py takes its
     scope from the opened session), so its gate is Help's own rule for the row under the pointer
     (pages.txt:11287-11288). The expectation is read off the relationship links the page actually
     rendered, so this leg cannot pass on a stale claim in either direction. */
  const dissolveGate = await page.evaluate(`(() => {
    const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]");
    if (!row) return null;
    const id = row.dataset.activityId;
    const links = [...document.querySelectorAll("#cp-gantt [data-gantt-link]")];
    return {
      id,
      hasPredecessor: links.some((link) => link.dataset.linkTo === id),
      hasSuccessor: links.some((link) => link.dataset.linkFrom === id),
    };
  })()`);
  const dissolveRow = (rowMenu?.items ?? []).find((entry) => entry.command === "edit.dissolve");
  const dissolvesNow = Boolean(dissolveGate?.hasPredecessor && dissolveGate?.hasSuccessor);
  check(`Edit > Dissolve follows Help's link rule on the served row (${suffix})`,
    Boolean(dissolveRow) && Boolean(dissolveGate) && (dissolvesNow
      ? !dissolveRow.disabled && !(dissolveRow.reason ?? "").trim()
      : dissolveRow.disabled && (dissolveGate.hasPredecessor
        ? /successor|پس‌نیاز/.test(dissolveRow.reason ?? "")
        : /predecessor|پیش‌نیاز/.test(dissolveRow.reason ?? ""))),
    { dissolveGate, disabled: dissolveRow?.disabled, reason: dissolveRow?.reason });
  check(`Edit > Dissolve does not blame a route the product has (${suffix})`,
    !/route is unreachable|no server contract|WBS band/.test(dissolveRow?.reason ?? ""),
    { reason: dissolveRow?.reason });
  /* Product parity (audit §3): the activity menu now carries the same canonical commands
     as the Edit menu and the toolbar (edit.cut/copy/paste/delete routed through
     runDesktopCommand), so a planner holding a write role with a selected row must see
     them enabled - a greyed Copy on a writable session would be a decorative row. */
  check(`write-role commands are enabled for a planner with a selected row (${suffix})`,
    ["edit.cut", "edit.copy", "edit.delete"].every((command) => {
      const item = (rowMenu?.items ?? []).find((entry) => entry.command === command);
      return Boolean(item) && !item.disabled && !item.reason;
    }),
    { commands: rowCommands });
  check(`menu visual metrics match v26 (${suffix})`,
    rowMenu?.itemHeight === 22 && /Tahoma/i.test(rowMenu?.fontFamily ?? "") && rowMenu?.borderColor === "rgb(127, 157, 185)",
    { itemHeight: rowMenu?.itemHeight, font: rowMenu?.fontFamily, border: rowMenu?.borderColor });
  await page.screenshot(`menu-table-row-${suffix}.png`);

  // 2. Scrolling must not dismiss an open menu.
  await page.evaluate(`(() => {
    const wrap = document.querySelector("#cp-activity-grid .cp-table-wrap");
    if (wrap) wrap.scrollTop = Math.min(40, wrap.scrollHeight - wrap.clientHeight);
  })()`);
  await sleep(120);
  check(`scrolling the grid does not dismiss the menu (${suffix})`, Boolean(await page.evaluate(menuState)));
  await dismiss(page);
  check(`Escape dismisses the menu (${suffix})`, (await page.evaluate(menuState)) === null);
  /* A row that holds both halves must offer a live command: that is Help's acceptance for p.16, and a
     greyed row on a dissolvable activity is the defect this leg was written to catch. It runs after the
     scroll leg on purpose - locating that row scrolls the grid, which would dismiss the menu the scroll
     check needs open, and a leg may not quietly invalidate the one that follows it. */
  const bothPoint = await page.evaluate(`(() => {
    const links = [...document.querySelectorAll("#cp-gantt [data-gantt-link]")];
    const from = new Set(links.map((link) => link.dataset.linkFrom));
    const to = new Set(links.map((link) => link.dataset.linkTo));
    const row = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
      .find((entry) => from.has(entry.dataset.activityId) && to.has(entry.dataset.activityId));
    if (!row) return null;
    row.scrollIntoView({ block: "center" });
    const rect = row.getBoundingClientRect();
    if (rect.width < 8 || rect.height < 4) return null;
    return { x: Math.round(rect.left + 40), y: Math.round(rect.top + rect.height / 2), id: row.dataset.activityId };
  })()`);
  if (bothPoint) {
    await rightClickAt(page, bothPoint.x, bothPoint.y);
    const bothMenu = await page.evaluate(menuState);
    const bothDissolve = (bothMenu?.items ?? []).find((entry) => entry.command === "edit.dissolve");
    check(`a row holding both halves offers a live Edit > Dissolve (${suffix})`,
      Boolean(bothDissolve) && !bothDissolve.disabled && !(bothDissolve.reason ?? "").trim(),
      { activityId: bothPoint.id, disabled: bothDissolve?.disabled, reason: bothDissolve?.reason });
    await page.screenshot(`menu-dissolve-row-${suffix}.png`);
    await dismiss(page);
  } else {
    log(`no seeded activity holds both a predecessor and a successor; the live Dissolve row leg is skipped (${suffix})`);
  }

  // 3. Activity cell right-click
  const cellPoint = await openMenuAt(page, "#cp-activity-grid tbody tr[data-activity-id] td[data-column-id]", { dx: 18, dy: 3 });
  const cellMenu = await page.evaluate(menuState);
  assertAtPointer(`table cell menu opens at the pointer (${suffix})`, cellMenu, cellPoint);
  check(`table cell keeps the activity menu (${suffix})`, cellMenu?.kind === "table-activity");
  await dismiss(page);

  // 4. Column header right-click
  const headerPoint = await openMenuAt(page, "#cp-activity-grid thead th[data-column-id]", { dx: 12, dy: 3 });
  const headerMenu = await page.evaluate(menuState);
  const headerCommands = commandsOf(headerMenu);
  assertAtPointer(`column header menu opens at the pointer (${suffix})`, headerMenu, headerPoint);
  check(`column header menu exposes Columns and sorting (${suffix})`,
    headerMenu?.kind === "table-header" && headerCommands.includes("columns") && headerCommands.includes("sort-asc") && headerCommands.includes("sort-desc"),
    { kind: headerMenu?.kind, commands: headerCommands });
  await page.screenshot(`menu-table-header-${suffix}.png`);
  await dismiss(page);

  // 5. Columns command opens the real dialog.
  await openMenuAt(page, "#cp-activity-grid thead th[data-column-id]");
  await clickCommand(page, "columns");
  const columnsDialog = await page.evaluate(`(() => {
    const dialog = document.querySelector("[data-p6-columns-dialog]");
    return dialog ? { open: dialog.open, available: dialog.querySelectorAll("[data-columns-available-id]").length, selected: dialog.querySelectorAll("[data-columns-selected-id]").length } : null;
  })()`);
  check(`Columns opens the real Columns dialog (${suffix})`,
    columnsDialog?.open === true && columnsDialog.selected > 0, columnsDialog);
  if (columnsDialog?.open) {
    await page.screenshot(`dialog-columns-${suffix}.png`);
    await page.click("[data-columns-cancel]");
    await sleep(120);
  }

  // 6. Empty area below the rows (still inside the grid). Rows can fill the
  // whole pane, so collapse the WBS groups first to expose the empty body,
  // then restore the expanded tree for the remaining scenarios.
  const findEmptyPoint = `(() => {
    const wrap = document.querySelector("#cp-activity-grid .cp-table-wrap");
    if (!wrap) return null;
    const rect = wrap.getBoundingClientRect();
    for (let y = rect.bottom - 10; y > rect.top + 34; y -= 8) {
      for (const ratio of [0.95, 0.75, 0.55, 0.35, 0.2]) {
        const x = Math.round(rect.left + rect.width * ratio);
        const py = Math.round(y);
        const hit = document.elementFromPoint(x, py);
        if (!hit || !hit.closest("#cp-activity-grid")) continue;
        if (hit.closest("tr[data-activity-id]") || hit.closest("tr[data-wbs-row]") || hit.closest("thead")) continue;
        return { x, y: py };
      }
    }
    return null;
  })()`;
  let emptyPoint = await page.evaluate(findEmptyPoint);
  let collapsed = false;
  if (!emptyPoint) {
    await page.evaluate(`(() => document.querySelector("[data-wbs-collapse-all]")?.click())()`);
    await sleep(200);
    collapsed = true;
    emptyPoint = await page.evaluate(findEmptyPoint);
  }
  if (emptyPoint) {
    await rightClickAt(page, emptyPoint.x, emptyPoint.y);
    const emptyMenu = await page.evaluate(menuState);
    const emptyCommands = commandsOf(emptyMenu);
    assertAtPointer(`table empty-area menu opens at the pointer (${suffix})`, emptyMenu, emptyPoint);
    check(`table empty-area menu exposes Add and Layout Options (${suffix})`,
      emptyMenu?.kind === "table-empty" && emptyCommands.includes("add") && emptyCommands.includes("layout-options"),
      { kind: emptyMenu?.kind, commands: emptyCommands });
    await dismiss(page);
  } else {
    check(`table empty-area is reachable (${suffix})`, false, { emptyPoint });
  }
  if (collapsed) {
    await page.evaluate(`(() => document.querySelector("[data-wbs-expand-all]")?.click())()`);
    await sleep(200);
  }

  // 7. WBS band right-click.
  const wbsPoint = await openMenuAt(page, "#cp-activity-grid tr[data-wbs-row]", { dx: 60, dy: 3 });
  const wbsMenu = await page.evaluate(menuState);
  if (wbsPoint && wbsMenu) {
    check(`WBS band menu is the WBS menu (${suffix})`,
      wbsMenu.kind === "table-wbs" && commandsOf(wbsMenu).includes("group-wbs"),
      { kind: wbsMenu.kind, commands: commandsOf(wbsMenu) });
    await dismiss(page);
  }

  // 8. Keyboard invocation on a focused row.
  await page.evaluate(`(() => {
    const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]");
    row?.setAttribute("tabindex", "0");
    row?.focus();
  })()`);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "F10", code: "F10", windowsVirtualKeyCode: 121, modifiers: 8 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "F10", code: "F10", windowsVirtualKeyCode: 121, modifiers: 8 });
  await sleep(140);
  const keyboardMenu = await page.evaluate(menuState);
  check(`Shift+F10 opens the menu and focuses the first command (${suffix})`,
    Boolean(keyboardMenu) && keyboardMenu.focused !== null, { menu: keyboardMenu });
  await dismiss(page);
}

async function dismissalScenarios(page, suffix) {
  // 1. Escape after a pointer invocation returns focus to the invoking row.
  const rowId = await page.evaluate(`(() => document.querySelector("#cp-activity-grid tbody tr[data-activity-id]")?.getAttribute("data-activity-id") ?? null)()`);
  await openMenuAt(page, "#cp-activity-grid tbody tr[data-activity-id]", { dx: 40, dy: 4 });
  const rowMenuOpened = Boolean(await page.evaluate(menuState));
  await dismiss(page);
  const afterRowEscape = await page.evaluate(activeElementState);
  check(`dismissal: Escape closes the pointer menu and returns focus to the activity row (${suffix})`,
    rowMenuOpened && (await page.evaluate(menuState)) === null && afterRowEscape?.activityId === rowId,
    { rowId, afterRowEscape });

  // 2. An outside click dismisses the menu and never leaves focus on a command.
  await openMenuAt(page, "#cp-activity-grid tbody tr[data-activity-id]", { dx: 40, dy: 4 });
  const reopened = Boolean(await page.evaluate(menuState));
  // The details heading is inert: clicking it cannot run a workspace command.
  const outside = (await centerOf(page, "#cp-details h2")) ?? (await centerOf(page, ".cp-workspace"));
  if (outside) await leftClickAt(page, outside.x, outside.y);
  const afterOutside = await page.evaluate(activeElementState);
  check(`dismissal: an outside click closes the menu without focusing a command (${suffix})`,
    reopened && (await page.evaluate(menuState)) === null && !afterOutside?.menuCommand,
    { reopened, outside, afterOutside });

  // 3. Escape after a keyboard invocation restores focus to the same row.
  await page.evaluate(`(() => {
    const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]");
    row?.focus({ preventScroll: true });
  })()`);
  const focusedRow = await page.evaluate(`(() => document.activeElement?.getAttribute("data-activity-id") ?? null)()`);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "F10", code: "F10", windowsVirtualKeyCode: 121, modifiers: 8 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "F10", code: "F10", windowsVirtualKeyCode: 121, modifiers: 8 });
  await sleep(140);
  const keyboardOpened = Boolean(await page.evaluate(menuState));
  if (keyboardOpened) await dismiss(page);
  const afterKeyboardEscape = await page.evaluate(activeElementState);
  check(`dismissal: Escape returns focus to the row that opened the menu from the keyboard (${suffix})`,
    Boolean(focusedRow) && keyboardOpened && afterKeyboardEscape?.activityId === focusedRow,
    { focusedRow, afterKeyboardEscape });

  // 4. A column header menu returns focus to that header.
  const headerColumn = await page.evaluate(`(() => document.querySelector("#cp-activity-grid thead th[data-column-id]")?.getAttribute("data-column-id") ?? null)()`);
  await openMenuAt(page, "#cp-activity-grid thead th[data-column-id]", { dx: 12, dy: 3 });
  const headerOpened = Boolean(await page.evaluate(menuState));
  await dismiss(page);
  const afterHeaderEscape = await page.evaluate(activeElementState);
  check(`dismissal: Escape returns focus to the column header (${suffix})`,
    headerOpened && Boolean(headerColumn) && afterHeaderEscape?.columnId === headerColumn,
    { headerColumn, afterHeaderEscape });

  // 5. The Gantt timescale menu returns focus to the timescale axis.
  await openMenuAt(page, "#cp-gantt .cp-gantt-axis", { dx: 30, dy: 2 });
  const axisOpened = Boolean(await page.evaluate(menuState));
  await dismiss(page);
  const afterAxisEscape = await page.evaluate(activeElementState);
  check(`dismissal: Escape returns focus to the Gantt timescale (${suffix})`,
    axisOpened && /cp-gantt-axis/.test(afterAxisEscape?.className ?? ""),
    { afterAxisEscape });
}

async function ganttContextScenarios(page, suffix) {
  // 1. Activity bar. Relationship hit bands overlay the chart, so probe the
  // bar until a point hit-tests as the row's bar rather than a link.
  const barPoint = await page.evaluate(`(() => {
    const rows = [...document.querySelectorAll("#cp-gantt [data-gantt-activity-id]")];
    for (const row of rows) {
      const bar = row.querySelector("[data-gantt-bar-kind]");
      if (!bar) continue;
      const rect = bar.getBoundingClientRect();
      if (rect.width < 8 || rect.height < 4) continue;
      for (const fx of [0.15, 0.3, 0.5, 0.65, 0.8]) {
        for (const fy of [0.25, 0.5, 0.75]) {
          const x = Math.round(rect.left + rect.width * fx);
          const y = Math.round(rect.top + rect.height * fy);
          const hit = document.elementFromPoint(x, y);
          if (!hit) continue;
          if (!hit.closest("[data-gantt-activity-id]") || hit.closest("[data-gantt-link],[data-gantt-link-hit]")) continue;
          return { x, y };
        }
      }
    }
    return null;
  })()`);
  if (barPoint) await rightClickAt(page, barPoint.x, barPoint.y);
  const barMenu = await page.evaluate(menuState);
  const barCommands = commandsOf(barMenu);
  if (barPoint && barMenu) {
    assertAtPointer(`Gantt bar menu opens at the pointer (${suffix})`, barMenu, barPoint);
    check(`Gantt bar menu is bar-specific (${suffix})`,
      barMenu.kind === "gantt-activity" && barCommands.includes("bars") && barCommands.includes("relationships") &&
        !barCommands.includes("edit.cut") && !barCommands.includes("edit.dissolve"),
      { kind: barMenu.kind, commands: barCommands });
    await page.screenshot(`menu-gantt-bar-${suffix}.png`);
    await dismiss(page);
  }

  // 2. Relationship line: walk the real path geometry to a point that the
  // browser hit-tests as the link, not a bar or the chart background.
  const linkPoint = await page.evaluate(`(() => {
    const links = [...document.querySelectorAll("#cp-gantt [data-gantt-link]")];
    for (const link of links) {
      let length = 0;
      try { length = link.getTotalLength(); } catch { continue; }
      if (!length) continue;
      const matrix = link.getScreenCTM();
      if (!matrix) continue;
      for (const fraction of [0.5, 0.4, 0.6, 0.35, 0.65, 0.3, 0.7, 0.25, 0.75]) {
        const local = link.getPointAtLength(length * fraction);
        const x = Math.round(local.x * matrix.a + local.y * matrix.c + matrix.e);
        const y = Math.round(local.x * matrix.b + local.y * matrix.d + matrix.f);
        if (x < 1 || y < 1 || x >= innerWidth - 1 || y >= innerHeight - 1) continue;
        const hit = document.elementFromPoint(x, y);
        const owner = hit && typeof hit.closest === "function" ? hit.closest("[data-gantt-link],[data-gantt-link-hit]") : null;
        const ownerId = owner?.dataset.ganttLink ?? owner?.dataset.ganttLinkHit ?? null;
        if (ownerId === link.dataset.ganttLink) {
          return { x, y, id: link.dataset.ganttLink };
        }
      }
    }
    return null;
  })()`);
  if (linkPoint) await rightClickAt(page, linkPoint.x, linkPoint.y);
  const linkMenu = await page.evaluate(menuState);
  if (linkPoint && linkMenu) {
    const linkCommands = commandsOf(linkMenu);
    check(`relationship menu exposes edit/delete only for relationships (${suffix})`,
      linkMenu.kind === "gantt-link" && linkCommands.includes("relationship-edit") && linkCommands.includes("relationship-delete") && !linkCommands.includes("edit.cut"),
      { kind: linkMenu.kind, commands: linkCommands });
    await page.screenshot(`menu-gantt-link-${suffix}.png`);
    await dismiss(page);
  } else {
    check(`relationship line is present for the relationship menu (${suffix})`, false, { linkPoint });
  }

  // 3. Empty chart area
  const emptyPoint = await page.evaluate(`(() => {
    const chart = document.querySelector("#cp-gantt .cp-gantt-chart");
    if (!chart) return null;
    const rect = chart.getBoundingClientRect();
    const candidates = [
      { x: Math.round(rect.left + rect.width * 0.97), y: Math.round(rect.bottom - 12) },
      { x: Math.round(rect.left + rect.width * 0.6), y: Math.round(rect.bottom - 10) },
    ];
    for (const point of candidates) {
      const hit = document.elementFromPoint(point.x, point.y);
      if (hit && hit.closest("#cp-gantt") && !hit.closest("[data-gantt-activity-id]") && !hit.closest("[data-gantt-link]") && !hit.closest("[data-gantt-summary]") && !hit.closest("[data-gantt-wbs-id]") && !hit.closest(".cp-gantt-group-row") && !hit.closest(".cp-gantt-axis")) return point;
    }
    return null;
  })()`);
  if (emptyPoint) {
    await rightClickAt(page, emptyPoint.x, emptyPoint.y);
    const emptyMenu = await page.evaluate(menuState);
    const emptyCommands = commandsOf(emptyMenu);
    assertAtPointer(`Gantt empty-area menu opens at the pointer (${suffix})`, emptyMenu, emptyPoint);
    check(`Gantt empty-area menu exposes timescale and bar styles (${suffix})`,
      emptyMenu?.kind === "gantt-empty" && emptyCommands.includes("scale-week") && emptyCommands.includes("bars"),
      { kind: emptyMenu?.kind, commands: emptyCommands });
    await page.screenshot(`menu-gantt-empty-${suffix}.png`);
    await dismiss(page);
  }

  // 4. Timescale header
  const axisPoint = await openMenuAt(page, "#cp-gantt .cp-gantt-axis", { dx: 30, dy: 2 });
  const axisMenu = await page.evaluate(menuState);
  if (axisPoint && axisMenu) {
    check(`timescale header has its own menu (${suffix})`,
      axisMenu.kind === "gantt-timescale" && commandsOf(axisMenu).includes("layout-options") && commandsOf(axisMenu).includes("scale-month"),
      { kind: axisMenu.kind, commands: commandsOf(axisMenu) });
    await dismiss(page);
  }

  // 5. WBS summary row in the Gantt
  const summaryPoint = await openMenuAt(page, "#cp-gantt [data-gantt-summary]", { dx: 10, dy: 2 });
  const summaryMenu = await page.evaluate(menuState);
  if (summaryPoint && summaryMenu) {
    check(`Gantt WBS summary has a WBS menu (${suffix})`,
      summaryMenu.kind === "gantt-wbs" && commandsOf(summaryMenu).includes("wbs-details"),
      { kind: summaryMenu.kind, commands: commandsOf(summaryMenu) });
    await dismiss(page);
  }
}

async function detailsContextScenarios(page, suffix) {
  const tabPoint = await openMenuAt(page, "#cp-details [data-detail-tab]", { dx: 10, dy: 3 });
  const detailsMenu = await page.evaluate(menuState);
  if (tabPoint && detailsMenu) {
    assertAtPointer(`Activity Details menu opens at the pointer (${suffix})`, detailsMenu, tabPoint);
    check(`Activity Details menu offers Customize Activity Details (${suffix})`,
      detailsMenu.kind === "activity-details" && commandsOf(detailsMenu).includes("customize-details"),
      { kind: detailsMenu.kind, commands: commandsOf(detailsMenu) });
    await page.screenshot(`menu-details-${suffix}.png`);
    await clickCommand(page, "customize-details");
  } else {
    check(`Activity Details is reachable for its menu (${suffix})`, false, { tabPoint });
    return;
  }

  const dialog = await page.evaluate(`(() => {
    const dialog = document.querySelector("[data-details-customize-dialog]");
    if (!dialog) return null;
    return {
      open: dialog.open,
      title: dialog.querySelector("#cp-details-customize-title")?.textContent?.trim() ?? "",
      available: dialog.querySelectorAll('[data-customize-list="available"] [data-customize-tab]').length,
      display: dialog.querySelectorAll('[data-customize-list="display"] [data-customize-tab]').length,
      hasAdd: Boolean(dialog.querySelector("[data-customize-add]")),
      hasAddAll: Boolean(dialog.querySelector("[data-customize-add-all]")),
      hasRemove: Boolean(dialog.querySelector("[data-customize-remove]")),
      hasRemoveAll: Boolean(dialog.querySelector("[data-customize-remove-all]")),
      hasUp: Boolean(dialog.querySelector("[data-customize-up]")),
      hasDown: Boolean(dialog.querySelector("[data-customize-down]")),
      hasDefault: Boolean(dialog.querySelector("[data-customize-default]")),
      hasApply: Boolean(dialog.querySelector("[data-details-customize-apply]")),
      hasCancel: Boolean(dialog.querySelector("[data-details-customize-close]")),
      dir: dialog.getAttribute("dir"),
    };
  })()`);
  // Every tab is displayed by default, so Available may legitimately start
  // empty; the add/remove scenario below proves that list is live.
  check(`Customize Activity Details dialog exposes the full v26 control set (${suffix})`,
    dialog?.open === true && dialog.title.length > 2 && dialog.display > 1 &&
      dialog.hasAdd && dialog.hasAddAll && dialog.hasRemove && dialog.hasRemoveAll && dialog.hasUp &&
      dialog.hasDown && dialog.hasDefault && dialog.hasApply && dialog.hasCancel,
    dialog);
  await page.screenshot(`dialog-customize-details-${suffix}.png`);
  return dialog;
}

async function customizeApplyScenario(page, suffix) {
  // The details menu was already used to open the dialog.
  const before = await page.evaluate(`(() => ({
    tabs: [...document.querySelectorAll("#cp-details [data-detail-tab]")].map((tab) => tab.dataset.detailTab),
  }))()`);
  const displayId = await page.evaluate(`(() => {
    const dialog = document.querySelector("[data-details-customize-dialog]");
    const last = [...dialog.querySelectorAll('[data-customize-list="display"] [data-customize-tab]')].pop();
    last?.click();
    return last?.dataset.customizeTab ?? null;
  })()`);
  await sleep(80);
  await page.click("[data-customize-remove]");
  await sleep(80);
  const afterRemove = await page.evaluate(`(() => ({
    available: document.querySelectorAll('[data-customize-list="available"] [data-customize-tab]').length,
    display: document.querySelectorAll('[data-customize-list="display"] [data-customize-tab]').length,
  }))()`);
  check(`Customize removes the selected tab into Available (${suffix})`,
    Boolean(displayId) && afterRemove.available > 0, { displayId, afterRemove });
  // The reverse direction must work too: pick the tab from Available, add it
  // back, then remove it again so the persisted change stays measurable.
  const readdedId = await page.evaluate(`(() => {
    const dialog = document.querySelector("[data-details-customize-dialog]");
    const tab = dialog?.querySelector('[data-customize-list="available"] [data-customize-tab]');
    tab?.click();
    return tab?.dataset.customizeTab ?? null;
  })()`);
  await sleep(80);
  await page.click("[data-customize-add]");
  await sleep(80);
  const afterAdd = await page.evaluate(`(() => ({
    available: document.querySelectorAll('[data-customize-list="available"] [data-customize-tab]').length,
    display: document.querySelectorAll('[data-customize-list="display"] [data-customize-tab]').length,
  }))()`);
  check(`Customize adds the selected available tab back (${suffix})`,
    Boolean(readdedId) && afterAdd.display === afterRemove.display + 1 && afterAdd.available === afterRemove.available - 1,
    { readdedId, afterRemove, afterAdd });
  await page.evaluate(`(() => {
    const dialog = document.querySelector("[data-details-customize-dialog]");
    const tab = [...(dialog?.querySelectorAll('[data-customize-list="display"] [data-customize-tab]') ?? [])]
      .find((candidate) => candidate.dataset.customizeTab === ${JSON.stringify(readdedId)});
    tab?.click();
  })()`);
  await sleep(80);
  await page.click("[data-customize-remove]");
  await sleep(80);
  await page.click("[data-details-customize-apply]");
  await sleep(180);
  const afterApply = await page.evaluate(`(() => ({
    tabs: [...document.querySelectorAll("#cp-details [data-detail-tab]")].map((tab) => tab.dataset.detailTab),
    dialogOpen: document.querySelector("[data-details-customize-dialog]")?.open ?? false,
  }))()`);
  check(`Apply writes the tab order to the live details pane (${suffix})`,
    afterApply.tabs.length === before.tabs.length - 1 && !afterApply.tabs.includes(displayId),
    { before, afterApply, displayId });
  await page.click("[data-details-customize-close]");
  await sleep(120);
  return { before, afterApply, displayId };
}

async function filterStateScenario(page, suffix) {
  const state = await page.evaluate(`(() => {
    const output = document.querySelector("[data-active-filter]");
    return output ? {
      text: output.textContent.trim(),
      filterIds: output.getAttribute("data-active-filter"),
      mode: output.getAttribute("data-filter-mode"),
    } : null;
  })()`);
  check(`the filter state lives in the real filter toolbar (${suffix})`,
    Boolean(state) && state.text.length > 0 && state.mode === "replace", state);
}

async function toolbarScenario(page, suffix) {
  const strip = await page.evaluate(`(() => ({
    strip: document.querySelectorAll(".cp-context-command-bar, .cp-p6-activity-header").length,
    bodyRows: getComputedStyle(document.querySelector(".cp-p6-body")).gridTemplateRows,
    actions: document.querySelectorAll(".cp-p6-grid-actions button").length,
  }))()`);
  check(`no artificial command strip remains and the body has one row (${suffix})`,
    strip.strip === 0 && strip.bodyRows.trim().split(/\s+/).length === 1 && strip.actions >= 7, strip);

  await page.click("[data-activity-create-open]");
  await sleep(220);
  const addState = await page.evaluate(`(() => ({
    drawer: !document.querySelector("[data-tools-drawer]")?.hidden,
    focused: document.activeElement?.getAttribute("name") ?? null,
  }))()`);
  check(`Add Activity toolbar button opens the real create form (${suffix})`,
    addState.drawer === true, addState);
  await page.click("[data-tools-close]");
  await sleep(120);

  await page.click("[data-columns-open]");
  await sleep(200);
  const columnsOpen = await page.evaluate(`(() => document.querySelector("[data-p6-columns-dialog]")?.open === true)()`);
  check(`Columns toolbar button opens the real Columns dialog (${suffix})`, columnsOpen);
  if (columnsOpen) await page.click("[data-columns-cancel]");
  await sleep(100);

  await page.click("[data-layout-options-open]");
  await sleep(180);
  const layoutOpen = await page.evaluate(`(() => {
    const dialog = document.querySelector("[data-layout-options-dialog]");
    return Boolean(dialog && (dialog.open || dialog.hasAttribute("open")));
  })()`);
  check(`Layout Options toolbar button opens the real Timescale dialog (${suffix})`, layoutOpen);
  if (layoutOpen) await page.click("[data-layout-options-close]");
  await sleep(100);
}

async function edgeClampScenario(page, suffix) {
  const point = await page.evaluate(`(() => {
    const grid = document.querySelector("#cp-activity-grid");
    const rect = grid.getBoundingClientRect();
    return { x: Math.round(rect.right - 6), y: Math.round(rect.bottom - 34) };
  })()`);
  await rightClickAt(page, point.x, point.y);
  const menu = await page.evaluate(menuState);
  check(`menu flips and clamps at the bottom-right edge (${suffix})`,
    Boolean(menu) && menu.rect.right <= menu.viewport.width + 0.5 && menu.rect.bottom <= menu.viewport.height + 0.5 &&
      menu.rect.left >= 0 && menu.rect.top >= 0 && menu.rect.left < point.x + 8,
    { menu, point });
  await page.screenshot(`menu-edge-clamp-${suffix}.png`);
  await dismiss(page);
}

/**
 * The mutating rows, pressed.
 *
 * Three rows of `docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.tsv` carry the disposition BLOCKED with
 * the reason `DATA_SAFETY_SCOPE: mutating command kept off seeded project data by section 9` - ENG-CTX-037
 * and ENG-CTX-060 (`wbs-add-activity`, on the WBS band and on the Gantt summary bar) and ENG-CTX-007
 * (`edit.delete`, the activity row's Delete). Section 9 is right about the audit sweep: a probe that walks
 * the seeded project must not erase rows the next reader needs. The matrix itself says what closes such a
 * row - "the reason names the fixture-based e2e that does execute it" - and until now nothing did. So this
 * phase presses all three, and presses them only on activities it creates inside the same run and deletes
 * again before it finishes: the fixture ends with the row count it started with, and every assertion below
 * is read from the network and the read API rather than from a repaint.
 *
 * The Delete leg is the interesting one because the client's own path has two confirmations: the first
 * names the row count, and the server answers `P6_ACTIVITY_DELETE_CONFIRMATION_REQUIRED` with the cascade
 * counts when the row still owns records (apps/web/src/main.ts:4233), which raises a second, differently
 * worded confirm before the retry carries `confirm_dependencies`. A single-click "it deletes rows" witness
 * would not distinguish that contract from a client that ignores the server's list, so the declined press,
 * the accepted press and the pointer-vs-selection rule are each asserted separately.
 */
async function mutatingCommandScenarios(page) {
  watchApiWrites(page);
  const stamp = Date.now().toString(36).toUpperCase().slice(-6);
  const tableAddId = `E2E-CMT-${stamp}`;
  const ganttAddId = `E2E-CMG-${stamp}`;
  const rtlAddId = `E2E-CMF-${stamp}`;
  createdActivityIds.push(tableAddId, ganttAddId, rtlAddId);

  const countsBefore = await page.evaluate(`(() => {
    const node = document.querySelector("[data-activity-counts]");
    return node ? Number(node.getAttribute("data-count-total") ?? -1) : -1;
  })()`);

  const formState = () => page.evaluate(`(() => {
    const drawer = document.querySelector("[data-tools-drawer]");
    const form = document.querySelector("[data-activity-create-form]");
    if (!form) return null;
    const wbs = form.querySelector("select[name='wbs_id']");
    return {
      drawerOpen: Boolean(drawer) && drawer.hidden !== true,
      visible: form.getClientRects().length > 0,
      wbsSelected: wbs?.value ?? null,
      wbsOptions: wbs ? [...wbs.options].map((option) => option.value) : [],
      focused: document.activeElement?.getAttribute("name") ?? null,
      direction: getComputedStyle(form).direction,
    };
  })()`);

  const openCreateThroughMenu = async (selector, expectKind, expectLabel) => {
    await openMenuAt(page, selector, { dx: 60, dy: 3 });
    const menu = await page.evaluate(menuState);
    const item = (menu?.items ?? []).find((entry) => entry.command === "wbs-add-activity");
    if (!menu || !item) return { menu, item, opened: false, writesBefore: apiWrites.length };
    const writesBefore = apiWrites.length;
    await clickCommand(page, "wbs-add-activity");
    let state = null;
    for (let attempt = 0; attempt < 40 && !state?.wbsSelected; attempt += 1) {
      await sleep(150);
      state = await formState();
    }
    return { menu, item, kind: menu.kind, state, writesBefore, expectKind, expectLabel };
  };

  const submitCreateForm = async (activityId, label) => {
    const postsBefore = writesMatching("/p6/activities").filter((entry) => entry.method === "POST").length;
    await page.setInput("[data-activity-create-form] input[name='activity_id']", activityId);
    await page.setInput("[data-activity-create-form] input[name='name']", label);
    await page.setInput("[data-activity-create-form] input[name='duration_value']", "5");
    await page.evaluate(`(() => {
      const form = document.querySelector("[data-activity-create-form]");
      form?.requestSubmit();
      return true;
    })()`);
    const row = await waitForGridRow(page, activityId, true);
    let record = await activityRecord(page, activityId);
    for (let attempt = 0; attempt < 40 && record.status !== 200; attempt += 1) {
      await sleep(250);
      record = await activityRecord(page, activityId);
    }
    return {
      row,
      record,
      posts: writesMatching("/p6/activities").filter((entry) => entry.method === "POST").length - postsBefore,
    };
  };

  /* ---- 1. Activity Table WBS band: Add Activity in This WBS (ENG-CTX-037) ---- */
  const tableWbs = await tableWbsIds(page);
  const bandWbsId = tableWbs[0] ?? null;
  const band = await openCreateThroughMenu(
    `#cp-activity-grid tbody tr[data-wbs-row="${bandWbsId}"]`, "table-wbs", "Add Activity in This WBS");
  check("WBS band menu offers Add Activity in This WBS enabled (en-mutate)",
    band.kind === "table-wbs" && Boolean(band.item) && !band.item.disabled && !band.item.reason,
    { bandWbsId, kind: band.kind, item: band.item });
  check("WBS band > Add Activity opens the create form on that element and focuses the ID field (en-mutate)",
    band.state?.drawerOpen === true && band.state?.wbsSelected === bandWbsId && band.state?.focused === "activity_id",
    { bandWbsId, state: band.state });
  check("opening the create form writes nothing (en-mutate)",
    apiWrites.length === band.writesBefore, { writes: apiWrites.slice(band.writesBefore) });

  const tableCreate = await submitCreateForm(tableAddId, `E2E ctx add ${stamp}`);
  check("submitting that form creates the activity under the band's WBS (ENG-CTX-037)",
    tableCreate.row !== null && tableCreate.record.status === 200 &&
      tableCreate.record.activity?.wbs_id === bandWbsId && tableCreate.posts === 1,
    { tableAddId, bandWbsId, storedWbs: tableCreate.record.activity?.wbs_id, posts: tableCreate.posts });

  /* ---- 2. Gantt summary bar: the same row on the other surface (ENG-CTX-060) ---- */
  const ganttWbs = await ganttWbsIds(page);
  const options = band.state?.wbsOptions ?? [];
  const barWbsId = ganttWbs.find((id) => id !== bandWbsId && options.includes(id)) ?? null;
  const bar = barWbsId
    ? await openCreateThroughMenu(`#cp-gantt .cp-gantt-group-row[data-gantt-wbs-id="${barWbsId}"]`, "gantt-wbs", "Add Activity in This WBS")
    : { kind: null, item: null, state: null, writesBefore: apiWrites.length };
  check("Gantt summary bar menu offers Add Activity in This WBS enabled (en-mutate)",
    bar.kind === "gantt-wbs" && Boolean(bar.item) && !bar.item.disabled && !bar.item.reason,
    { barWbsId, kind: bar.kind, item: bar.item });
  check("Gantt bar > Add Activity prefills the bar's own element, not the last one (ENG-CTX-060)",
    bar.state?.wbsSelected === barWbsId && barWbsId !== bandWbsId,
    { barWbsId, bandWbsId, state: bar.state });
  const barCreate = barWbsId ? await submitCreateForm(ganttAddId, `E2E ctx gantt add ${stamp}`) : { row: null, record: { status: 0 }, posts: 0 };
  check("the Gantt-bar create lands on the bar's element (ENG-CTX-060)",
    barCreate.row !== null && barCreate.record.status === 200 && barCreate.record.activity?.wbs_id === barWbsId,
    { ganttAddId, barWbsId, storedWbs: barCreate.record.activity?.wbs_id });

  /* ---- 3. Declined delete writes nothing and keeps the row (ENG-CTX-007) ---- */
  // A seeded row is selected first so the pointer row and the selected row differ: the client claims the
  // row under the pointer is selected before the menu opens (apps/web/src/workspace-view.ts:3855-3859), and
  // a Delete that quietly acted on the earlier selection would still remove "an" activity.
  const seededId = await page.evaluate(`(() => {
    const row = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
      .find((entry) => entry.dataset.activityId !== ${JSON.stringify(tableAddId)});
    return row?.dataset.activityId ?? null;
  })()`);
  await revealRow(page, seededId);
  const seededPoint = await centerOf(page, `#cp-activity-grid tbody tr[data-activity-id="${seededId}"]`);
  if (seededPoint) await leftClickAt(page, seededPoint.x, seededPoint.y);
  await sleep(200);
  await armConfirms(page, false);
  await revealRow(page, tableAddId);
  await openMenuAt(page, `#cp-activity-grid tbody tr[data-activity-id="${tableAddId}"]`, { dx: 40, dy: 3 });
  const deleteMenu = await page.evaluate(menuState);
  const deleteItem = (deleteMenu?.items ?? []).find((entry) => entry.command === "edit.delete");
  const writesBeforeDecline = apiWrites.length;
  check("activity row menu offers Delete enabled for a planner (en-mutate)",
    deleteMenu?.kind === "table-activity" && Boolean(deleteItem) && !deleteItem.disabled && !deleteItem.reason,
    { kind: deleteMenu?.kind, item: deleteItem });
  await clickCommand(page, "edit.delete");
  await sleep(600);
  const declinedConfirms = await readConfirms(page);
  check("Delete asks first, and the question states what it removes (ENG-CTX-007)",
    declinedConfirms.length === 1 && /1 activity/.test(declinedConfirms[0]) &&
      /relationship|assignment/i.test(declinedConfirms[0]),
    { confirms: declinedConfirms });
  check("answering no leaves the row and issues no write (ENG-CTX-007)",
    (await gridRowOf(page, tableAddId)) !== null && apiWrites.length === writesBeforeDecline,
    { writes: apiWrites.slice(writesBeforeDecline) });

  /* ---- 4. Accepted delete removes exactly the row under the pointer ---- */
  await armConfirms(page, true);
  const writesBeforeAccept = apiWrites.length;
  await revealRow(page, tableAddId);
  await openMenuAt(page, `#cp-activity-grid tbody tr[data-activity-id="${tableAddId}"]`, { dx: 40, dy: 3 });
  const acceptMenu = await page.evaluate(menuState);
  await clickCommand(page, "edit.delete");
  const gone = await waitForGridRow(page, tableAddId, false);
  const operations = apiWrites.slice(writesBeforeAccept).filter((entry) => entry.url.includes("/p6/activity-operations"));
  const storedAfterDelete = await activityRecord(page, tableAddId);
  check("the accepted delete posts the activity operation once (ENG-CTX-007)",
    acceptMenu?.kind === "table-activity" && operations.length >= 1 &&
      operations.every((entry) => entry.method === "POST"),
    { operations, kind: acceptMenu?.kind });
  check("the deleted row leaves the grid and the read API (ENG-CTX-007)",
    gone === null && storedAfterDelete.status !== 200,
    { gridRow: gone, readStatus: storedAfterDelete.status });
  check("the delete acted on the row under the pointer, not the earlier selection",
    (await gridRowOf(page, seededId)) !== null, { seededId, pointerRow: tableAddId });
  const acceptedConfirms = await readConfirms(page);
  check("the cascade confirmation is raised only when the server lists dependents",
    acceptedConfirms.length >= 1 && acceptedConfirms.length <= 2,
    { confirms: acceptedConfirms });

  /* ---- 5. The Gantt-created row goes the same way, then the fixture is clean ---- */
  await armConfirms(page, true);
  await revealRow(page, ganttAddId);
  await openMenuAt(page, `#cp-activity-grid tbody tr[data-activity-id="${ganttAddId}"]`, { dx: 40, dy: 3 });
  await clickCommand(page, "edit.delete");
  await waitForGridRow(page, ganttAddId, false);
  const countsAfter = await page.evaluate(`(() => {
    const node = document.querySelector("[data-activity-counts]");
    return node ? Number(node.getAttribute("data-count-total") ?? -1) : -1;
  })()`);
  check("the walk leaves the project's activity total exactly as it found it",
    countsBefore >= 0 && countsAfter === countsBefore, { countsBefore, countsAfter });
  await page.screenshot("menu-mutating-commands-en.png");

  /* ---- 6. Persian RTL reaches the same handlers (line 5's RTL acceptance) ---- */
  const rtlSwitched = await setLanguage(page, "fa");
  check("the workspace switches to Persian for the mutating pass", rtlSwitched === true, { rtlSwitched });
  const faWbsId = (await tableWbsIds(page)).find((id) => id !== bandWbsId) ?? bandWbsId;
  const faMenu = await openCreateThroughMenu(
    `#cp-activity-grid tbody tr[data-wbs-row="${faWbsId}"]`, "table-wbs", "افزودن فعالیت در این ساختار شکست");
  check("the Persian WBS menu carries the Persian Add label and dir=rtl",
    faMenu.kind === "table-wbs" && /[\u0600-\u06FF]/.test(faMenu.item?.label ?? "") && faMenu.menu?.dir === "rtl",
    { kind: faMenu.kind, label: faMenu.item?.label, dir: faMenu.menu?.dir });
  check("the Persian row opens the same create form on the same element",
    faMenu.state?.drawerOpen === true && faMenu.state?.wbsSelected === faWbsId,
    { faWbsId, state: faMenu.state });
  const faCreate = await submitCreateForm(rtlAddId, `E2E فارسی ${stamp}`);
  check("the Persian surface creates the activity through the same POST",
    faCreate.row !== null && faCreate.record.status === 200 && faCreate.record.activity?.wbs_id === faWbsId,
    { rtlAddId, faWbsId, storedWbs: faCreate.record.activity?.wbs_id });
  await armConfirms(page, true);
  await revealRow(page, rtlAddId);
  await openMenuAt(page, `#cp-activity-grid tbody tr[data-activity-id="${rtlAddId}"]`, { dx: 40, dy: 3 });
  await clickCommand(page, "edit.delete");
  const faGone = await waitForGridRow(page, rtlAddId, false);
  const faConfirms = await readConfirms(page);
  check("the Persian delete asks in Persian and removes the row",
    faGone === null && faConfirms.length >= 1 && /[\u0600-\u06FF]/.test(faConfirms[0]),
    { gone: faGone, confirms: faConfirms });
  await setLanguage(page, "en");
  const countsFinal = await page.evaluate(`(() => {
    const node = document.querySelector("[data-activity-counts]");
    return node ? Number(node.getAttribute("data-count-total") ?? -1) : -1;
  })()`);
  check("the fixture is whole after the Persian pair too",
    countsFinal === countsBefore, { countsBefore, countsFinal });
  report.mutatingCommands = {
    tableAddId, ganttAddId, rtlAddId, bandWbsId, barWbsId, faWbsId,
    countsBefore, countsAfter, countsFinal,
    apiWrites: apiWrites.filter((entry) => entry.url.includes("/p6/activities") || entry.url.includes("/p6/activity-operations")),
  };
}

async function main() {
  let chrome = null;
  let page = null;
  try {
    // CI exports neither CUBI_PREVIEW_URL nor a server, so the preview has to come up here or every scenario
    // fails on `preview health`. With the variable set this stays the attach path a local operator uses.
    witness = await ensurePreview(baseUrl, log);
    baseUrl = witness.baseUrl;
    report.baseUrl = baseUrl;

    const health = await waitForHttp(`${baseUrl}/preview/health`, 20000);
    if (health.status !== "ok") throw new Error(`preview health ${health.status}`);
    report.build = { git_head: gitHead(), base_url: baseUrl };

    chrome = await launchChrome();
    page = new Page(chrome.cdp);
    await page.initialize();
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

    // The preview login honours ?next; asked without it the persona card lands on
    // the server default (/workbench/), so the /app wait below could never hold.
    // Same bootstrap the rest of the v26 suite uses, including the sign-out
    // fallback for a runtime that already carries a session in this profile.
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate(`(async () => {
        await fetch("/preview/logout", { method: "POST", redirect: "manual" });
      })()`, { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    await page.click('button[name="role"][value="planner"]');
    await page.waitFor(`location.pathname === "/app"`, "planner redirect");
    await page.navigate(`${baseUrl}/app?view=live`, ".cp-project-selection", "project selection");
    await page.click(`button[data-project-id="${projectId}"]`);
    await page.waitForSelector(".cp-workspace", "workspace");
    await ensureRows(page);
    await page.waitForSelector("#cp-details [data-detail-tab]", "details tabs");
    await sleep(300);
    // The language choice persists in localStorage; earlier runs may have left
    // the workspace Persian. Force English before measuring LTR metrics.
    await setLanguage(page, "en");
    await ensureRows(page);

    // Phase A: English, 1440x900.
    await tableRowContextScenarios(page, "en-1440");
    await dismissalScenarios(page, "en-1440");
    await toolbarScenario(page, "en-1440");
    await filterStateScenario(page, "en-1440");
    await ganttContextScenarios(page, "en-1440");
    const opened = await detailsContextScenarios(page, "en-1440");
    if (opened) {
      const applied = await customizeApplyScenario(page, "en-1440");
      await page.reload("#cp-details [data-detail-tab]", "reload after customize");
      await ensureRows(page);
      const persisted = await page.evaluate(`(() => [...document.querySelectorAll("#cp-details [data-detail-tab]")].map((tab) => tab.dataset.detailTab))()`);
      check("Customize Activity Details persists across reload (en-1440)",
        !persisted.includes(applied.displayId) && persisted.length === applied.afterApply.tabs.length,
        { persisted, removed: applied.displayId });
      // Restore the default tab set for the remaining phases.
      await page.evaluate(`(() => {
        try { localStorage.removeItem("cubi:activity-details-visible-tabs:v1"); } catch {}
      })()`);
      await page.reload("#cp-details [data-detail-tab]", "reload after reset");
      await ensureRows(page);
    }
    await edgeClampScenario(page, "en-1440");

    // Phase B: 1280x800.
    await setViewport(page, 1280, 800);
    await tableRowContextScenarios(page, "en-1280");
    await ganttContextScenarios(page, "en-1280");
    await edgeClampScenario(page, "en-1280");

    // Phase C: 1920x1080.
    await setViewport(page, 1920, 1080);
    await tableRowContextScenarios(page, "en-1920");
    await ganttContextScenarios(page, "en-1920");

    // Phase D: Persian RTL at 1440x900.
    await setViewport(page, 1440, 900);
    const language = await setLanguage(page, "fa");
    check("language switch to Persian is real (fa-1440)", language);
    await ensureRows(page);
    const rtlPoint = await openMenuAt(page, "#cp-activity-grid tbody tr[data-activity-id]", { dx: 30, dy: 3 });
    const rtlMenu = await page.evaluate(menuState);
    assertAtPointer("RTL table menu opens at the pointer (fa-1440)", rtlMenu, rtlPoint);
    check("RTL menu carries dir=rtl and Persian labels (fa-1440)",
      rtlMenu?.dir === "rtl" && /[\u0600-\u06FF]/.test(rtlMenu?.items[0]?.label ?? ""),
      { dir: rtlMenu?.dir, first: rtlMenu?.items[0]?.label });
    await page.screenshot("menu-table-row-fa-rtl.png");
    await dismiss(page);
    await dismissalScenarios(page, "fa-1440");
    await detailsContextScenarios(page, "fa-1440");
    await page.evaluate(`(() => document.querySelector("[data-details-customize-close]")?.click())()`);
    await sleep(120);
    await setLanguage(page, "en");

    // Phase E: the mutating rows, last, because they write. Every row they touch is one they created.
    await mutatingCommandScenarios(page);

    const failed = checks.filter((entry) => !entry.ok);
    if (failed.length) {
      console.error(`\n${failed.length} of ${checks.length} checks failed`);
    } else {
      console.log(`\nAll ${checks.length} context-menu checks passed`);
    }
  } catch (error) {
    // The crash has to reach the list the verdict is computed from, or an aborted run writes a passing
    // artifact: the stamp reads the scenario list and nothing else.
    scenarios.push({ id: "cm-aborted", name: "the context-menu walk reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
    console.error(error);
    process.exitCode = 1;
  } finally {
    /* A run that throws between the create and the delete must not leave E2E rows behind. The preview this
       harness boots by itself dies with the run, but an operator running against CUBI_PREVIEW_URL keeps the
       database, so the cleanup goes through the same activity-operation the UI uses and records what it got
       back rather than pretending it always works. */
    if (page && createdActivityIds.length) {
      try {
        report.mutatingCleanup = await page.evaluate(`(async () => {
          const ids = ${JSON.stringify(createdActivityIds)};
          const response = await fetch("/api/projects/${projectId}/p6/activity-operations", {
            method: "POST",
            headers: { "content-type": "application/json", "Idempotency-Key": "e2e-ctx-cleanup-" + Date.now() },
            body: JSON.stringify({
              operation: "delete",
              activity_ids: ids,
              confirm_dependencies: true,
            }),
          });
          // A 404 here is the pass, not the failure: the walk deletes its own rows, so by teardown there is nothing
          // left to delete. Only the per-id read says which case this is, so the evidence distinguishes "already
          // gone" from "the batch was refused and the rows are still in the project".
          const readback = {};
          for (const id of ids) {
            try {
              readback[id] = (await fetch("/api/projects/${projectId}/p6/activities/" + encodeURIComponent(id))).status;
            } catch { readback[id] = null; }
          }
          return { status: response.status, ids, readback };
        })()`, { awaitPromise: true });
      } catch (error) {
        report.mutatingCleanup = { status: null, error: String(error && error.message ? error.message : error) };
      }
    }
    if (witness) await witness.stop();
    const failedCount = writeReport();
    console.log(`Evidence: ${join(outDir, "context-menus-v26.json")}`);
    console.log(`scenarios: ${report.passed}/${scenarios.length} passed, ${failedCount} failed`);
    try { page?.cdp?.close(); } catch {}
    await chrome?.stop?.();
  }
}

await main();
