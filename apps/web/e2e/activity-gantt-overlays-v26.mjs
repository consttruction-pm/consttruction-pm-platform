#!/usr/bin/env node
/**
 * Version 26 Gantt overlay acceptance (ACT-011).
 *
 * Proves in the real preview that the Data Date the server publishes in the
 * project schedule settings reaches the status bar, the Activity Details pane
 * and the Gantt line at the exact same position as its day tick; that the Bars
 * dialog edits draw the line and the progress-point line without writing any
 * schedule data; that the progress points are read against the Data Date the
 * way P6 reads them - including reading every point back out of the drawn path
 * and re-classifying it against the line's own position and the painted tick
 * spacing, so the behind/on/ahead counts on the layer are checked rather than
 * trusted; that the settings travel with the saved layout and are restored after
 * a full reload; that the baseline editor stays honest when the
 * project has no baseline dates; and that the overlays hold in en LTR and fa
 * RTL at 1280, 1366 and 1920 widths.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4201 \
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/activity-gantt-overlays-v26.mjs
 *
 * CB-69 adds scenarios 09-11: View > Progress Spotlight paints the band between the data date and
 * one timescale increment, the curtain's edge drags and keyboard-steps by whole increments, and none
 * of it writes schedule data (engineering pages.txt:15039-15112, :3155-3162).
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-13";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "activity-gantt-overlays-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `activity-gantt-overlays-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const projectId = "preview-rps-01";
const dataDate = "2026-10-12";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scheduleWrites = [];
const scenarios = [];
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

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `activity-gantt-overlays-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setViewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await sleep(400);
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
  assert(changed, `language selector did not accept ${locale}`);
  await sleep(900);
}

async function clickVisible(page, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const element = [...document.querySelectorAll(${JSON.stringify(selector)})]
      .find((item) => item.getClientRects().length > 0 && !item.disabled);
    if (!element) return false;
    element.click();
    return true;
  })()`);
  assert(clicked, `${label} is missing`);
  await sleep(350);
}

async function openBars(page) {
  await clickVisible(page, '[data-desktop-command="dialog.bars"]', "Bars command");
  await page.waitFor('Boolean(document.querySelector(\'[data-desktop-dialog="bars"]\')?.open)', "bars dialog");
  await sleep(250);
}

async function readBarsDialog(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector('[data-desktop-dialog="bars"]');
    if (!dialog) return null;
    const dataDateFieldset = [...dialog.querySelectorAll("fieldset")].find((item) => (item.querySelector("legend")?.textContent || "").trim().toLowerCase().startsWith("data date"));
    const text = dialog.textContent || "";
    return {
      open: dialog.open,
      dataDateDisabled: dataDateFieldset ? dataDateFieldset.disabled : null,
      dataDateNote: dataDateFieldset?.querySelector(".cp-dialog-note")?.textContent?.trim() ?? "",
      mentionsDataDate: text.includes(${JSON.stringify(dataDate)}),
      baselineNote: /No baseline dates are loaded/.test(text),
      progressField: Boolean(dialog.querySelector('[name="gantt.progressLine.visible"]')),
    };
  })()`);
}

/**
 * Applies the requested Bars-dialog fields and submits with OK. Values are set
 * on the real controls, so the form's FormData path is the one under test.
 */
async function applyBars(page, fields, label) {
  const applied = await page.evaluate(`(() => {
    const dialog = document.querySelector('[data-desktop-dialog="bars"]');
    if (!dialog) return "missing";
    const fields = ${JSON.stringify(fields)};
    for (const [name, value] of Object.entries(fields)) {
      const control = dialog.querySelector('[name="' + name + '"]');
      if (!control) return "missing:" + name;
      if (control.type === "checkbox") control.checked = Boolean(value);
      else control.value = String(value);
    }
    const ok = dialog.querySelector("[data-dialog-ok]");
    if (!ok) return "no-ok";
    ok.click();
    return "ok";
  })()`);
  assert(applied === "ok", `${label}: Bars dialog did not submit (${applied})`);
  await sleep(550);
}

async function readLayout(page, scope) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${projectId}/p6/layouts/" + ${JSON.stringify(scope)} + "/activity");
    let body = null;
    try { body = await response.json(); } catch (error) { body = null; }
    return { status: response.status, body };
  })()`, { awaitPromise: true });
}

async function saveLayout(page) {
  await clickVisible(page, '[data-desktop-command="layout.save"]', "Save Layout");
  let latest = null;
  for (let attempt = 0; attempt < 40; attempt += 1) {
    await sleep(200);
    for (const scope of ["project", "user"]) {
      const saved = await readLayout(page, scope);
      if (saved.status !== 200 || !saved.body) continue;
      latest = saved;
      const gantt = saved.body.metadata?.presentation?.gantt;
      if (gantt?.dataDateLine && gantt?.progressLine) return saved;
    }
  }
  throw new Error(`layout save did not persist the Gantt overlays (status ${latest?.status ?? "none"})`);
}

/** Gantt overlays, axis tick, chrome and details read from the live DOM. */
async function overlayState(page) {
  return page.evaluate(`(() => {
    const round = (value) => Math.round(value * 10) / 10;
    const line = document.querySelector("[data-gantt-data-date]");
    const lineStyle = line ? getComputedStyle(line) : null;
    const labelStyle = line ? getComputedStyle(line.querySelector(".cp-gantt-data-date-label")) : null;
    const body = document.querySelector("#cp-gantt [data-gantt-body]");
    const bodyRect = body?.getBoundingClientRect() ?? null;
    const lineRect = line?.getBoundingClientRect() ?? null;
    const tick = document.querySelector('[data-gantt-tick="${dataDate}"]');
    const ticks = [...document.querySelectorAll("#cp-gantt [data-gantt-tick]")].map((item) => ({
      date: item.getAttribute("data-gantt-tick"),
      leftPercent: round(Number.parseFloat(item.style.left)),
    }));
    const svg = document.querySelector(".cp-gantt-progress-line-layer");
    const path = document.querySelector("[data-gantt-progress-line]");
    const pathStyle = path ? getComputedStyle(path) : null;
    const statusCells = [...document.querySelectorAll("[data-statusbar] .cp-statusbar-cell")]
      .map((cell) => (cell.textContent || "").trim());
    const dataDateCell = statusCells.find((text) => /^Data Date:|^تاریخ داده:/.test(text)) ?? "";
    return {
      line: line ? {
        date: line.getAttribute("data-gantt-data-date"),
        leftPercent: round(Number.parseFloat(line.style.left)),
        className: line.className,
        label: (line.textContent || "").trim(),
        colorVariable: lineStyle?.getPropertyValue("--cp-data-date-color").trim(),
        width: lineStyle?.width,
        backgroundColor: lineStyle?.backgroundColor,
        borderLeftStyle: lineStyle?.borderLeftStyle,
        borderRightStyle: lineStyle?.borderRightStyle,
        borderLeftWidth: lineStyle?.borderLeftWidth,
        borderRightWidth: lineStyle?.borderRightWidth,
        height: round(lineRect?.height ?? 0),
        withinBody: Boolean(
          bodyRect && lineRect &&
          lineRect.top >= bodyRect.top - 2 && lineRect.bottom <= bodyRect.bottom + 2 &&
          lineRect.left >= bodyRect.left - 2 && lineRect.right <= bodyRect.right + 2,
        ),
        labelStyle: labelStyle ? {
          fontSize: labelStyle.fontSize,
          backgroundColor: labelStyle.backgroundColor,
          color: labelStyle.color,
        } : null,
      } : null,
      tickLeftPercent: tick ? round(Number.parseFloat(tick.style.left)) : null,
      ticks,
      progress: svg && path ? {
        points: Number(path.getAttribute("data-gantt-progress-line")),
        dataDate: svg.getAttribute("data-gantt-progress-data-date"),
        behind: Number(svg.getAttribute("data-gantt-progress-behind")),
        on: Number(svg.getAttribute("data-gantt-progress-on")),
        ahead: Number(svg.getAttribute("data-gantt-progress-ahead")),
        color: pathStyle?.stroke,
        width: pathStyle?.strokeWidth,
        pathLength: (path.getAttribute("d") || "").length,
      } : null,
      dataDateCell,
      details: document.querySelector("#cp-details")?.innerText ?? "",
      detailsVisible: Boolean(document.querySelector("#cp-details") && !document.querySelector("#cp-details").hidden),
      criticalBars: document.querySelectorAll("#cp-gantt .cp-gantt-bar.is-critical").length,
      baselineBars: document.querySelectorAll('#cp-gantt .cp-gantt-bar[data-gantt-bar-kind="baseline"]').length,
      dayTicks: document.querySelectorAll("#cp-gantt [data-gantt-tick]").length,
      scaleMode: document.querySelector("#cp-gantt [data-gantt-scale-mode]")?.getAttribute("data-gantt-scale-mode") ?? null,
      dir: document.documentElement.dir || "ltr",
      lang: document.documentElement.lang || "en",
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      chartLeft: round(document.querySelector("#cp-gantt")?.getBoundingClientRect().left ?? 0),
      chartRight: round(document.querySelector("#cp-gantt")?.getBoundingClientRect().right ?? 0),
    };
  })()`);
}

/**
 * The progress points as the page actually drew them. The renderer writes each
 * point into the path's `d` in the layer's viewBox, so a point's horizontal
 * position is its x as a fraction of that box; the half-day band
 * `progressPointRelation` treats as "on schedule" is derived from the spacing of
 * the day ticks on screen rather than from a constant this file carries over from
 * the source, so a change to either side of that rule shows up here as a
 * disagreement and not as a passing test.
 */
async function progressGeometry(page) {
  return page.evaluate(`(() => {
    const svg = document.querySelector(".cp-gantt-progress-line-layer");
    const path = document.querySelector("[data-gantt-progress-line]");
    const line = document.querySelector("[data-gantt-data-date]");
    const round = (value) => Math.round(value * 1000) / 1000;
    const box = (svg?.getAttribute("viewBox") || "").split(/\\s+/).map(Number);
    const width = box.length === 4 && Number.isFinite(box[2]) && box[2] > 0 ? box[2] : null;
    const pairs = (path?.getAttribute("d") || "").split(/[ML]/).map((pair) => pair.trim().split(/\\s+/).map(Number));
    const points = pairs
      .filter((pair) => pair.length === 2 && pair.every(Number.isFinite))
      .map(([x, y]) => ({ xPercent: round((x / width) * 100), y }));
    const ticks = [...document.querySelectorAll("[data-gantt-tick]")]
      .map((item) => Number.parseFloat(item.style.left))
      .filter((value) => Number.isFinite(value))
      .sort((a, b) => a - b);
    const gaps = ticks.slice(1).map((left, index) => round(left - ticks[index])).filter((gap) => gap > 0).sort((a, b) => a - b);
    return {
      points,
      viewBoxWidth: width,
      lineLeftPercent: line ? round(Number.parseFloat(line.style.left)) : null,
      dayPercent: gaps.length ? gaps[0] : null,
      tickCount: ticks.length,
      declared: svg ? {
        behind: Number(svg.getAttribute("data-gantt-progress-behind")),
        on: Number(svg.getAttribute("data-gantt-progress-on")),
        ahead: Number(svg.getAttribute("data-gantt-progress-ahead")),
      } : null,
      barRows: document.querySelectorAll("#cp-gantt [data-gantt-activity-id]").length,
    };
  })()`);
}

function assertNoScheduleWrites(label) {
  const writes = scheduleWrites.splice(0);
  assert(writes.length === 0, `${label}: overlay edits wrote schedule data: ${writes.map((item) => `${item.method} ${item.url}`).join(", ")}`);
}

/**
 * Position the timescale itself assigns to a date, interpolated between the
 * drawn ticks. Day mode thins its tick labels on long projects, so the exact
 * date may not own a tick; the ticks either side still define the same scale.
 */
function expectedLeftPercent(ticks, iso) {
  const ms = Date.parse(`${iso}T00:00:00Z`);
  const points = ticks
    .map((tick) => ({ ms: Date.parse(`${tick.date}T00:00:00Z`), left: tick.leftPercent }))
    .filter((point) => Number.isFinite(point.ms) && Number.isFinite(point.left))
    .sort((a, b) => a.ms - b.ms);
  const exact = points.find((point) => point.ms === ms);
  if (exact) return exact.left;
  const before = [...points].reverse().find((point) => point.ms < ms);
  const after = points.find((point) => point.ms > ms);
  if (!before || !after) return null;
  return before.left + ((ms - before.ms) / (after.ms - before.ms)) * (after.left - before.left);
}

async function waitForDataDate(page) {
  await page.waitFor(
    `(() => {
      const cell = [...document.querySelectorAll("[data-statusbar] .cp-statusbar-cell")]
        .find((item) => /^Data Date:|^تاریخ داده:/.test((item.textContent || "").trim()));
      return Boolean(cell && cell.textContent.includes(${JSON.stringify(dataDate)}));
    })()`,
    "status bar Data Date",
    15000,
  );
}

async function selectDayScale(page) {
  const state = await overlayState(page);
  if (state.scaleMode !== "day") await clickVisible(page, '[data-gantt-scale="day"]', "day timescale");
  await sleep(450);
}

async function revealDetails(page) {
  const state = await overlayState(page);
  if (!state.detailsVisible) await clickVisible(page, '[data-desktop-command="view.toggle-details"]', "Show Activity Details");
}

/** Press a real key through CDP, the same way the shell's own listeners see it. */
async function pressKey(page, event) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", ...event });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...event });
  await sleep(180);
}

// modifiers: Alt = 1, Shift = 8. `p` is Help's Progress Spotlight letter (engineering pages.txt:2104).
const KEY = {
  altV: { key: "v", code: "KeyV", windowsVirtualKeyCode: 86, nativeVirtualKeyCode: 86, modifiers: 1 },
  p: { key: "p", code: "KeyP", windowsVirtualKeyCode: 80, nativeVirtualKeyCode: 80 },
  shiftP: { key: "p", code: "KeyP", windowsVirtualKeyCode: 80, nativeVirtualKeyCode: 80, modifiers: 8 },
  arrowRight: { key: "ArrowRight", code: "ArrowRight", windowsVirtualKeyCode: 39, nativeVirtualKeyCode: 39 },
  shiftArrowRight: { key: "ArrowRight", code: "ArrowRight", windowsVirtualKeyCode: 39, nativeVirtualKeyCode: 39, modifiers: 8 },
  home: { key: "Home", code: "Home", windowsVirtualKeyCode: 36, nativeVirtualKeyCode: 36 },
};

async function focusShellMenu(page, menuId) {
  const menuSelector = JSON.stringify(`[data-desktop-menu="${menuId}"]`);
  const focused = await page.evaluate(`(() => {
    const trigger = [...document.querySelectorAll(${menuSelector})]
      .find((element) => element.getClientRects().length > 0);
    if (!trigger) return "no menubar trigger";
    trigger.focus();
    return document.activeElement === trigger ? "menubar trigger" : "focus refused";
  })()`);
  assert(focused === "menubar trigger", `could not focus the ${menuId} menu for the chord: ${focused}`);
}

function addIsoDays(iso, days) {
  return new Date(Date.parse(`${iso}T00:00:00Z`) + days * 86400000).toISOString().slice(0, 10);
}

/**
 * Everything CB-69 paints, read back out of the live board: the band the board publishes, the curtain's
 * own box, the draggable edge, the note, the rail button's pressed state, and every row with its mark and
 * its primary bar's box. The assertions below re-derive the highlight from these numbers instead of from a
 * copied constant, so a stale expectation fails rather than a stale chart.
 */
async function spotlightRead(page) {
  return page.evaluate(`(() => {
    const round = (value) => Math.round(value * 10) / 10;
    const board = document.querySelector("#cp-gantt .cp-gantt-board");
    const body = document.querySelector("#cp-gantt [data-gantt-body]");
    const layer = document.querySelector("#cp-gantt .cp-gantt-spotlight");
    const edge = document.querySelector('#cp-gantt [data-spotlight-resize="east"]');
    const rail = [...document.querySelectorAll('[data-tool-command-id="tools.progress-spotlight"]')]
      .find((element) => element.getClientRects().length > 0) ?? null;
    const item = document.querySelector('[data-desktop-item="view.progress-spotlight"]');
    if (!board) return null;
    return {
      board: {
        mode: board.getAttribute("data-gantt-scale-mode"),
        days: Number.parseFloat(board.getAttribute("data-gantt-days")),
        spotlight: board.getAttribute("data-gantt-spotlight"),
        from: board.getAttribute("data-gantt-spotlight-from"),
        to: board.getAttribute("data-gantt-spotlight-to"),
        increments: board.getAttribute("data-gantt-spotlight-increments"),
        rows: board.getAttribute("data-gantt-spotlight-rows"),
        band: board.getAttribute("data-gantt-spotlight-band"),
        drag: board.getAttribute("data-gantt-spotlight-drag"),
      },
      bodyWidth: round(body?.getBoundingClientRect().width ?? 0),
      layer: layer
        ? { left: round(Number.parseFloat(layer.style.left)), width: round(Number.parseFloat(layer.style.width)) }
        : null,
      edge: edge
        ? {
          span: edge.getAttribute("data-spotlight-span"),
          incrementDays: Number.parseFloat(edge.getAttribute("data-spotlight-increment-days")),
          left: round(Number.parseFloat(edge.style.left)),
          role: edge.getAttribute("role"),
          min: edge.getAttribute("aria-valuemin"),
          max: edge.getAttribute("aria-valuemax"),
          now: edge.getAttribute("aria-valuenow"),
          valueText: edge.getAttribute("aria-valuetext"),
        }
        : null,
      note: document.querySelector("#cp-gantt .cp-gantt-spotlight-note")?.textContent?.trim() ?? "",
      ticks: Object.fromEntries([...document.querySelectorAll("#cp-gantt [data-gantt-tick]")].map((tick) => [
        tick.getAttribute("data-gantt-tick"), round(Number.parseFloat(tick.style.left)),
      ])),
      rows: [...document.querySelectorAll("#cp-gantt [data-gantt-activity-id]")].map((row) => {
        const bar = row.querySelector("[data-gantt-bar-primary='true']");
        return {
          id: row.getAttribute("data-gantt-activity-id"),
          mark: row.getAttribute("data-gantt-spotlight"),
          painted: row.classList.contains("is-spotlight") && !row.classList.contains("is-spotlight-out"),
          bar: bar
            ? {
              left: round(Number.parseFloat(bar.style.left)),
              right: round(Number.parseFloat(bar.style.left) + Number.parseFloat(bar.style.width)),
            }
            : null,
        };
      }),
      railActive: rail ? rail.classList.contains("is-active") : null,
      railDisabled: rail ? rail.disabled || rail.getAttribute("aria-disabled") === "true" : null,
      menuItem: item
        ? {
          access: item.getAttribute("data-desktop-item-access"),
          checked: item.getAttribute("aria-checked") === "true" || item.classList.contains("is-checked"),
          disabled: item.disabled || item.getAttribute("aria-disabled") === "true",
          command: item.getAttribute("data-desktop-command"),
        }
        : null,
    };
  })()`);
}

/** The highlight set re-derived from the boxes the chart itself drew, the way S08 re-reads the path. */
function spotlightMarks(read) {
  const bandLeft = read.layer ? read.layer.left : Number.NaN;
  const bandRight = read.layer ? read.layer.left + read.layer.width : Number.NaN;
  const inside = [];
  const mismatches = [];
  for (const row of read.rows) {
    if (!row.bar) {
      if (row.mark !== "out") mismatches.push(`${row.id} has no bar but is marked ${row.mark}`);
      continue;
    }
    const overlaps = row.bar.left < bandRight && row.bar.right > bandLeft;
    if (overlaps) inside.push(row.id);
    const expected = overlaps ? "in" : "out";
    if (row.mark !== expected) mismatches.push(`${row.id} bar ${row.bar.left}..${row.bar.right}% says ${expected}, painted ${row.mark}`);
    if (row.painted !== overlaps) mismatches.push(`${row.id} class disagrees with its mark`);
  }
  return { inside, mismatches };
}

async function main() {
  /* CI runs this harness with CUBI_PREVIEW_URL unset and never starts a server of its own, so the
     target has to be resolved through the shared boot helper: attach when the environment names a
     preview, otherwise boot a managed one on a free port with its own temp database. */
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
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
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "GET";
    const url = params.request?.url ?? "";
    if (method === "GET" || method === "HEAD" || !url.includes("/api/")) return;
    if (!url.includes("/p6/schedule/") && !url.includes("/activities/")) return;
    scheduleWrites.push({ method, url });
  });

  const report = {
    contract: "cubi-activity-gantt-overlays-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  function writeReport() {
    stampWitnessReport(report, scenarios);
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "activity-gantt-overlays-v26.json"), json);
    writeFileSync(join(evidenceDir, "activity-gantt-overlays-v26.json"), json);
  }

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
    await sleep(1500);

    /* Locale pin: the preview baseline renders Persian while this suite asserts the English catalog
       strings, so the verdict depended on whichever locale a previous scenario left in the profile
       (test-side:unpinned-locale). Scenarios below that need Persian call setLanguage(page, "fa")
       themselves; no expected value is relaxed by this pin. */
    await setLanguage(page, "en");

    await scenario("01", "the server Data Date reaches the chrome, Details and the Gantt line", async () => {
      scheduleWrites.length = 0;
      await waitForDataDate(page);
      await selectDayScale(page);
      await revealDetails(page);
      await page.click('#cp-activity-grid tbody tr[data-activity-id="A100"]');
      await page.waitFor(
        'Boolean(document.querySelector("#cp-details")?.innerText?.includes("2026-10-12"))',
        "Details pane Data date",
        15000,
      );
      const state = await overlayState(page);
      assert(state.line, "the Gantt draws no Data Date line");
      assert(state.line.date === dataDate, `line date is ${state.line.date}`);
      assert(state.line.label === "Data Date", `line label is ${JSON.stringify(state.line.label)}`);
      const expectedLeft = expectedLeftPercent(state.ticks, dataDate);
      assert(expectedLeft !== null, "the timescale has no tick around the Data Date");
      assert(Math.abs(state.line.leftPercent - expectedLeft) <= 0.6, `line at ${state.line.leftPercent}% is not on the timescale position ${Math.round(expectedLeft * 10) / 10}%`);
      assert(state.line.withinBody, "the Data Date line is not contained by the Gantt body");
      assert(state.line.height > 100, `the Data Date line height is ${state.line.height}px`);
      assert(state.line.colorVariable === "#c00000", `default line colour variable is ${state.line.colorVariable}`);
      assert(/Data Date:.*2026-10-12/.test(state.dataDateCell), `status bar shows ${JSON.stringify(state.dataDateCell)}`);
      assert(/data date/i.test(state.details) && state.details.includes(dataDate), `Details pane does not show the authoritative Data Date: ${JSON.stringify(state.details.slice(0, 300))}`);
      assert(state.criticalBars > 0, "no critical bar is drawn");
      assertNoScheduleWrites("reading the Data Date");
      await capture(page, "01-data-date-line-and-tick-en-1366");
      return {
        linePercent: state.line.leftPercent,
        expectedPercent: Math.round(expectedLeft * 10) / 10,
        statusBar: state.dataDateCell,
        lineHeight: state.line.height,
        criticalBars: state.criticalBars,
      };
    });

    await scenario("02", "the Bars dialog is enabled by the real date and draws the progress line", async () => {
      scheduleWrites.length = 0;
      await openBars(page);
      const dialog = await readBarsDialog(page);
      assert(dialog, "the Bars dialog did not open");
      assert(dialog.dataDateDisabled === false, "the Data Date fieldset is still disabled");
      assert(dialog.dataDateNote.includes(dataDate), `the Data Date note does not name the date: ${dialog.dataDateNote}`);
      assert(dialog.progressField, "the progress-line field is missing");
      await applyBars(page, {
        "gantt.progressLine.visible": true,
        "gantt.progressLine.thickness": 2,
        "gantt.progressLine.color": "#ff8800",
      }, "progress line");
      const state = await overlayState(page);
      assert(state.progress, "the progress line was not drawn");
      assert(state.progress.points === 14, `progress line joins ${state.progress.points} points, expected 14`);
      assert(state.progress.dataDate === dataDate, `progress line data date is ${state.progress.dataDate}`);
      const classified = state.progress.behind + state.progress.on + state.progress.ahead;
      assert(classified === state.progress.points, `${classified} classified points for ${state.progress.points} plotted points`);
      assert(state.progress.behind >= 3, `only ${state.progress.behind} progress points are behind the Data Date`);
      assert(state.progress.ahead >= 5, `only ${state.progress.ahead} progress points are ahead of the Data Date`);
      assert(state.progress.on === 0, `unexpected ${state.progress.on} on-schedule points at the fixture dates`);
      assert(state.progress.width === "2px", `progress line width is ${state.progress.width}`);
      assertNoScheduleWrites("enabling the progress line");
      await capture(page, "02-progress-line-en-1366");
      return {
        points: state.progress.points,
        behind: state.progress.behind,
        on: state.progress.on,
        ahead: state.progress.ahead,
        stroke: state.progress.color,
      };
    });

    await scenario("03", "Data Date style, thickness and colour reach the drawn line", async () => {
      scheduleWrites.length = 0;
      await openBars(page);
      await applyBars(page, {
        "gantt.dataDateLine.visible": true,
        "gantt.dataDateLine.style": "dashed",
        "gantt.dataDateLine.thickness": 4,
        "gantt.dataDateLine.color": "#00aa55",
      }, "dashed line");
      let state = await overlayState(page);
      assert(state.line, "the dashed Data Date line disappeared");
      assert(state.line.className.includes("is-dashed"), `line class is ${state.line.className}`);
      assert(state.line.colorVariable === "#00aa55", `line colour is ${state.line.colorVariable}`);
      const dashedWidth = state.line.borderLeftWidth === "1px" || state.line.borderRightWidth === "1px";
      assert(dashedWidth, `dashed line is ${state.line.borderLeftWidth}/${state.line.borderRightWidth}, not 1px`);
      const dashed = { width: state.line.borderLeftWidth, color: state.line.colorVariable, className: state.line.className };

      await openBars(page);
      await applyBars(page, {
        "gantt.dataDateLine.style": "solid",
        "gantt.dataDateLine.thickness": 4,
        "gantt.dataDateLine.color": "#112233",
      }, "solid line");
      state = await overlayState(page);
      assert(state.line, "the solid Data Date line disappeared");
      assert(state.line.className.includes("is-solid"), `line class is ${state.line.className}`);
      assert(state.line.width === "4px", `solid line width is ${state.line.width}`);
      assert(state.line.backgroundColor === "rgb(17, 34, 51)", `solid line colour is ${state.line.backgroundColor}`);
      assertNoScheduleWrites("editing the Data Date line");
      await capture(page, "03-data-date-solid-4px-en-1366");
      return {
        dashed,
        solidWidth: state.line.width,
        solidColor: state.line.backgroundColor,
      };
    });

    await scenario("04", "the overlay settings survive Save Layout and a full reload", async () => {
      scheduleWrites.length = 0;
      await openBars(page);
      await applyBars(page, {
        "gantt.dataDateLine.visible": true,
        "gantt.dataDateLine.style": "solid",
        "gantt.dataDateLine.thickness": 3,
        "gantt.dataDateLine.color": "#112233",
        "gantt.progressLine.visible": true,
        "gantt.progressLine.thickness": 2,
        "gantt.progressLine.color": "#ff8800",
      }, "persistable overlays");
      const saved = await saveLayout(page);
      const gantt = saved.body.metadata?.presentation?.gantt;
      assert(gantt?.dataDateLine?.thickness === 3, `saved data date thickness is ${gantt?.dataDateLine?.thickness}`);
      assert(gantt?.dataDateLine?.color === "#112233", `saved data date colour is ${gantt?.dataDateLine?.color}`);
      assert(gantt?.progressLine?.visible === true, "saved progress line is not visible");

      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "workspace after reload");
      await page.waitForSelector("#cp-gantt [data-gantt-scale]", "Gantt after reload");
      await sleep(1200);
      await waitForDataDate(page);
      const state = await overlayState(page);
      assert(state.line, "the saved Data Date line is not restored after reload");
      assert(state.line.width === "3px", `restored line width is ${state.line.width}`);
      assert(state.line.colorVariable === "#112233", `restored line colour is ${state.line.colorVariable}`);
      assert(state.progress, "the saved progress line is not restored after reload");
      assert(state.progress.dataDate === dataDate, "the restored progress line is not classified against the Data Date");
      assertNoScheduleWrites("restoring saved overlay settings");
      await capture(page, "04-overlays-restored-after-reload-en-1366");
      return {
        layoutRevision: saved.body.revision,
        savedGantt: gantt,
        restoredLineWidth: state.line.width,
        restoredProgressPoints: state.progress.points,
      };
    });

    await scenario("05", "baseline bars stay absent and honest without baseline dates", async () => {
      await openBars(page);
      const dialog = await readBarsDialog(page);
      assert(dialog, "the Bars dialog did not open");
      assert(dialog.baselineNote, "the Bars dialog does not explain the missing baseline dates");
      const state = await overlayState(page);
      assert(state.baselineBars === 0, `${state.baselineBars} baseline bars were invented`);
      await clickVisible(page, '[data-desktop-dialog="bars"] [data-dialog-cancel]', "Cancel");
      assertNoScheduleWrites("reviewing the baseline editor");
      return { baselineNote: dialog.baselineNote, baselineBars: state.baselineBars };
    });

    await scenario("06", "the overlays hold in fa RTL at 1280", async () => {
      await setViewport(page, 1280, 720);
      await setLanguage(page, "fa");
      await selectDayScale(page);
      const state = await overlayState(page);
      assert(state.dir === "rtl", `document direction is ${state.dir}`);
      assert(state.line, "the Data Date line is missing in RTL");
      assert(state.line.label === "تاریخ داده", `line label is ${JSON.stringify(state.line.label)}`);
      assert(state.line.date === dataDate, `RTL line date is ${state.line.date}`);
      const expectedLeft = expectedLeftPercent(state.ticks, dataDate);
      assert(expectedLeft !== null, "the RTL timescale has no tick around the Data Date");
      assert(Math.abs(state.line.leftPercent - expectedLeft) <= 0.6, `RTL line at ${state.line.leftPercent}% is not on the timescale position ${Math.round(expectedLeft * 10) / 10}%`);
      assert(state.line.withinBody, "the RTL Data Date line leaves the Gantt body");
      assert(state.progress?.points === 14, `RTL progress line joins ${state.progress?.points} points`);
      assert(state.overflow <= 0, `RTL page overflows by ${state.overflow}px`);
      await capture(page, "06-data-date-line-fa-rtl-1280");
      return {
        linePercent: state.line.leftPercent,
        expectedPercent: Math.round(expectedLeft * 10) / 10,
        label: state.line.label,
        overflow: state.overflow,
      };
    });

    await scenario("07", "the overlays hold at 1920 with critical bars intact", async () => {
      await setViewport(page, 1920, 1080);
      await setLanguage(page, "en");
      await selectDayScale(page);
      const state = await overlayState(page);
      assert(state.line, "the Data Date line is missing at 1920");
      assert(state.line.withinBody, "the Data Date line leaves the Gantt body at 1920");
      const expectedLeft = expectedLeftPercent(state.ticks, dataDate);
      assert(expectedLeft !== null, "the 1920 timescale has no tick around the Data Date");
      assert(Math.abs(state.line.leftPercent - expectedLeft) <= 0.6, `1920 line at ${state.line.leftPercent}% is not on the timescale position ${Math.round(expectedLeft * 10) / 10}%`);
      assert(state.progress?.points === 14, `1920 progress line joins ${state.progress?.points} points`);
      assert(state.criticalBars > 0, "critical bars disappeared at 1920");
      assert(state.overflow <= 0, `1920 page overflows by ${state.overflow}px`);
      await capture(page, "07-data-date-line-and-progress-en-1920");
      return {
        linePercent: state.line.leftPercent,
        expectedPercent: Math.round(expectedLeft * 10) / 10,
        criticalBars: state.criticalBars,
        overflow: state.overflow,
      };
    });
    await scenario("08", "the drawn path's own coordinates reproduce the layer's behind/on/ahead counts", async () => {
      scheduleWrites.length = 0;
      await setViewport(page, 1366, 768);
      await setLanguage(page, "en");
      await selectDayScale(page);
      const state = await overlayState(page);
      assert(state.progress, "the progress line is not drawn for the geometry leg");
      assert(state.line, "the Data Date line is not drawn for the geometry leg");
      const geo = await progressGeometry(page);
      assert(geo.viewBoxWidth !== null, "the progress layer carries no viewBox to read point positions out of");
      assert(geo.points.length === state.progress.points, `the path holds ${geo.points.length} points, the layer declares ${state.progress.points}`);
      assert(geo.lineLeftPercent !== null, "the Data Date line has no left position to classify against");
      assert(geo.dayPercent > 0, `the day ticks give no spacing to derive the tolerance from (${geo.tickCount} ticks)`);
      const tolerance = geo.dayPercent / 2;
      // The drawn coordinates keep two decimals of a 0..1000 viewBox, so a point is only
      // classifiable with certainty when it sits further from the band edge than that rounding.
      const slack = 0.05;
      const nearEdge = geo.points
        .map((point) => ({ x: point.xPercent, gap: Math.abs(Math.abs(point.xPercent - geo.lineLeftPercent) - tolerance) }))
        .filter((point) => point.gap <= slack);
      assert(nearEdge.length === 0, `points at ${nearEdge.map((point) => `${point.x}%`).join(", ")} sit within ${slack}% of the half-day band edge, where rounding could flip their class`);
      const tally = { behind: 0, on: 0, ahead: 0 };
      const inBand = [];
      for (const point of geo.points) {
        const relation = point.xPercent < geo.lineLeftPercent - tolerance
          ? "behind"
          : point.xPercent > geo.lineLeftPercent + tolerance ? "ahead" : "on";
        tally[relation] += 1;
        if (relation === "on") inBand.push(point.xPercent);
      }
      assert(tally.behind === geo.declared.behind, `the points sit ${tally.behind} left of the line, the layer declares ${geo.declared.behind} behind`);
      assert(tally.ahead === geo.declared.ahead, `the points sit ${tally.ahead} right of the line, the layer declares ${geo.declared.ahead} ahead`);
      assert(tally.on === geo.declared.on, `the points sit ${tally.on} within half a day of the line, the layer declares ${geo.declared.on} on`);
      assert(geo.declared.behind + geo.declared.on + geo.declared.ahead === geo.points.length, "the three classes do not cover every plotted point");
      assert(geo.declared.behind >= 3 && geo.declared.ahead >= 5, `the fixture no longer straddles the date: behind ${geo.declared.behind}, ahead ${geo.declared.ahead}`);
      assert(inBand.length === 0, `points at ${inBand.join("%, ")}% sit within half a day of the line and would classify as on schedule`);
      const xs = geo.points.map((point) => point.xPercent);
      assert(Math.min(...xs) < geo.lineLeftPercent, "no plotted point is left of the Data Date");
      assert(Math.max(...xs) > geo.lineLeftPercent, "no plotted point is right of the Data Date");
      assertNoScheduleWrites("reading the progress geometry");
      await capture(page, "08-progress-points-vs-data-date-en-1366");
      return {
        points: geo.points.length,
        lineLeftPercent: geo.lineLeftPercent,
        dayPercent: geo.dayPercent,
        tolerancePercent: Math.round(tolerance * 1000) / 1000,
        behind: geo.declared.behind,
        on: geo.declared.on,
        ahead: geo.declared.ahead,
        leftmost: Math.min(...xs),
        rightmost: Math.max(...xs),
      };
    });

    await scenario("09", "View > Progress Spotlight paints the band Help measures from the data date", async () => {
      scheduleWrites.length = 0;
      await waitForDataDate(page);
      await selectDayScale(page);
      const off = await spotlightRead(page);
      assert(off, "the Gantt board is not on screen");
      assert(off.board.spotlight === null, "the spotlight is on before anything turned it on");
      assert(!off.rows.some((row) => row.mark), "rows carry a spotlight mark while the feature is off");

      // Help's own route, twice over: the Hot Keys chord Alt-V, P (pages.txt:2104) and the Tools toolbar
      // icon (:15041-15042) have to drive the one state, and the View row is a checkmark (:3156).
      await focusShellMenu(page, "view");
      await pressKey(page, KEY.altV);
      const opened = await spotlightRead(page);
      assert(opened?.menuItem, "Alt+V did not raise the View menu with its Progress Spotlight row");
      assert(opened.menuItem.access === "p", `the row carries Help's letter as ${JSON.stringify(opened.menuItem.access)}`);
      assert(opened.menuItem.command === "view.toggle-progress-spotlight", "the row is not wired to the toggle");
      assert(opened.menuItem.disabled === false, `the row refuses a project that has a data date: ${opened.menuItem.access}`);
      assert(opened.menuItem.checked === false, "the row is checked before the chord runs");
      await pressKey(page, KEY.p);
      await page.waitFor(
        'document.querySelector("#cp-gantt .cp-gantt-board")?.getAttribute("data-gantt-spotlight") === "on"',
        "the spotlight band after Alt-V, P",
        15000,
      );
      const on = await spotlightRead(page);
      assert(on.board.from === dataDate, `the band starts at ${on.board.from}, the published data date is ${dataDate}`);
      assert(on.board.mode === "day", `the timescale is ${on.board.mode}, not the day scale this suite selects`);
      assert(on.board.increments === "1", "Help's default band is one timescale increment (:15107)");
      assert(on.board.to === addIsoDays(dataDate, 1), `a day scale steps one day, got ${on.board.to}`);
      assert(on.board.band === "visible", "the band falls outside the drawn window");
      // The curtain sits on the two day positions the axis itself publishes. Day mode thins its
      // tick labels and can start the drawn window between dates, so the position is interpolated
      // through the file's own helper, exactly as scenarios 01-08 read it (:307-324); demanding an
      // exact tick here was this leg's premise, not the product's failure. The refusal below names
      // the bracket it searched so a future red says what the axis actually drew.
      const tickList = Object.entries(on.ticks).map(([date, leftPercent]) => ({ date, leftPercent }));
      const sorted = tickList.map((tick) => tick.date).sort();
      const left = expectedLeftPercent(tickList, on.board.from);
      assert(left !== null, `the axis brackets no position for ${on.board.from}: ${tickList.length} ticks spanning ${sorted[0]} to ${sorted.at(-1)}`);
      const right = expectedLeftPercent(tickList, on.board.to) ?? left + 100 / on.board.days;
      const dayPercent = right > left ? right - left : 100 / on.board.days;
      assert(Math.abs(on.layer.left - left) <= 0.6, `curtain at ${on.layer.left}%, the ${on.board.from} tick is at ${left}%`);
      assert(Math.abs(on.layer.width - dayPercent) <= 0.7, `curtain is ${on.layer.width}% wide, one day is ${Math.round(dayPercent * 10) / 10}%`);
      // "highlights the activities that fall between the last data date and the new data date" (:3159-3162)
      const marks = spotlightMarks(on);
      assert(marks.mismatches.length === 0, `the row marks disagree with the drawn bars: ${marks.mismatches.slice(0, 4).join("; ")}`);
      assert(Number(on.board.rows) === marks.inside.length, `the board claims ${on.board.rows} rows, the boxes give ${marks.inside.length}`);
      assert(on.note.includes(on.board.from) && on.note.includes(on.board.to), `the note hides the window: ${on.note}`);
      assert(on.note.includes(String(marks.inside.length)), `the note counts ${marks.inside.length} rows differently`);
      // Help's other sentence would switch off automatic scheduling; CUBISITE has none, and the drag
      // proves it here: highlighting wrote nothing to the schedule.
      assert(/no automatic scheduling/i.test(on.note), `the note does not state the consequence: ${on.note}`);
      assertNoScheduleWrites("running Alt-V, P");

      // The rail icon is the same switch (Help :3155-3157), and a second press closes the band (:3156).
      assert(on.railActive === true, "the Tools toolbar icon is not pressed while the band is painted");
      await clickVisible(page, '[data-tool-command-id="tools.progress-spotlight"]', "Progress Spotlight rail icon");
      await sleep(450);
      const back = await spotlightRead(page);
      assert(back.board.spotlight === null, "the rail press did not disable the feature (:3156)");
      assert(back.railActive === false, "the icon stayed pressed after the band went away");
      assert(!back.rows.some((row) => row.mark), "row marks survived the switch-off");
      assertNoScheduleWrites("disabling the spotlight");
      await capture(page, "09-progress-spotlight-band-en-1366");
      return {
        from: on.board.from,
        to: on.board.to,
        increments: on.board.increments,
        rows: on.board.rows,
        inside: marks.inside,
        layer: on.layer,
        note: on.note,
        chord: `Alt-V, ${opened.menuItem.access}`,
      };
    });

    await scenario("10", "dragging the curtain's new-data-date edge widens the band by whole increments", async () => {
      scheduleWrites.length = 0;
      await clickVisible(page, '[data-tool-command-id="tools.progress-spotlight"]', "Progress Spotlight rail icon");
      await page.waitFor('Boolean(document.querySelector("#cp-gantt .cp-gantt-spotlight"))', "the spotlight curtain", 15000);
      const first = await spotlightRead(page);
      assert(first.edge, "the curtain paints no draggable new-data-date edge");
      assert(first.edge.incrementDays > 0, `the edge publishes an increment of ${first.edge.incrementDays} days`);
      // A press that never travels is Help's click on the line: it must not round jitter into a wider band.
      await page.drag('[data-spotlight-resize="east"]', 1, 0);
      await sleep(400);
      const jitter = await spotlightRead(page);
      assert(jitter.board.increments === first.board.increments, `a 1px press widened the band to ${jitter.board.increments}`);
      assert(jitter.board.drag === null, "the drag marker survived a released gesture");

      // Two whole increments of the displayed scale, measured with the board's own day-per-pixel rate.
      const delta = Math.round((2 * first.edge.incrementDays * first.bodyWidth) / first.board.days);
      await page.drag('[data-spotlight-resize="east"]', delta, 0);
      await sleep(650);
      const wide = await spotlightRead(page);
      assert(wide.board.increments === "3", `the drag committed ${wide.board.increments} increments, expected 3 from a ${delta}px pull`);
      assert(wide.board.to === addIsoDays(wide.board.from, 3), `a day scale three wide ends at ${addIsoDays(wide.board.from, 3)}, got ${wide.board.to}`);
      assert(wide.edge.span === "3" && wide.edge.now === "3", `the slider still reports ${wide.edge.now} of ${wide.edge.span}`);
      const marks = spotlightMarks(wide);
      assert(marks.mismatches.length === 0, `the widened band marks rows wrongly: ${marks.mismatches.slice(0, 4).join("; ")}`);
      assert(Number(wide.board.rows) === marks.inside.length, `the board counts ${wide.board.rows} rows against ${marks.inside.length} painted`);
      assert(marks.inside.length >= spotlightMarks(first).inside.length, "widening the window lost activities");
      assert(wide.board.drag === null, "the board still carries the drag marker after the pointer was released");
      assertNoScheduleWrites("dragging the spotlight edge");
      await capture(page, "10-progress-spotlight-drag-en-1366");
      return { delta, before: first.board.to, after: wide.board.to, rows: wide.board.rows, inside: marks.inside };
    });

    await scenario("11", "the curtain edge is a slider the keyboard can move too", async () => {
      scheduleWrites.length = 0;
      const before = await spotlightRead(page);
      assert(before.board.spotlight === "on", "the previous scenario left the spotlight off");
      const focused = await page.evaluate(`(() => {
        const edge = document.querySelector('#cp-gantt [data-spotlight-resize="east"]');
        if (!edge) return "no edge";
        edge.focus();
        return document.activeElement === edge ? "edge" : "focus refused";
      })()`);
      assert(focused === "edge", `could not focus the spotlight edge: ${focused}`);
      // A slider you can only step once per click is not a slider: every accepted step rebuilds the
      // board, so the focus has to survive the rebuild. The owner is read back rather than inferred
      // from the value, because a refused key and a value that happens to be unchanged look the same.
      const focusOwner = async () => page.evaluate(`(() => {
        const item = document.activeElement;
        if (!item || item === document.body) return "body";
        return item.getAttribute("data-spotlight-resize") === "east" ? "edge" : String(item.className || item.tagName);
      })()`);
      const slider = await spotlightRead(page);
      assert(slider.edge.role === "slider", `the edge declares role ${JSON.stringify(slider.edge.role)}`);
      assert(slider.edge.min === "1" && slider.edge.max === "3650", `the slider bounds are ${slider.edge.min}..${slider.edge.max}`);
      await pressKey(page, KEY.arrowRight);
      const one = await spotlightRead(page);
      assert(one.board.increments === "4", `ArrowRight gave ${one.board.increments}`);
      assert(one.board.to === addIsoDays(one.board.from, 4), `ArrowRight moved the new date to ${one.board.to}`);
      const afterStep = await focusOwner();
      assert(afterStep === "edge", `the first step moved the band but left the focus on ${afterStep}, so the next arrow has no owner`);
      await pressKey(page, KEY.shiftArrowRight);
      const five = await spotlightRead(page);
      assert(five.board.increments === "9", `Shift+ArrowRight gave ${five.board.increments}`);
      const afterWide = await focusOwner();
      assert(afterWide === "edge", `the wide step left the focus on ${afterWide}`);
      await pressKey(page, KEY.home);
      const home = await spotlightRead(page);
      const afterHome = await focusOwner();
      assert(afterHome === "edge", `Home left the focus on ${afterHome} instead of the slider it restored`);
      assert(home.board.increments === "1", `Home did not restore the one-increment band (:15107): ${home.board.increments}`);
      assert(spotlightMarks(home).mismatches.length === 0, "the keyboard steps left the row marks behind");
      assertNoScheduleWrites("keyboard-stepping the spotlight edge");
      // Leave the fixture as the suite found it: the feature off writes nothing and paints nothing.
      await clickVisible(page, '[data-tool-command-id="tools.progress-spotlight"]', "Progress Spotlight rail icon");
      await sleep(400);
      const off = await spotlightRead(page);
      assert(off.board.spotlight === null, "the switch-off press did not clear the band");
      await capture(page, "11-progress-spotlight-keyboard-en-1366");
      return {
        one: one.board.to,
        five: five.board.to,
        home: home.board.to,
        focusThrough: ["edge", afterStep, afterWide, afterHome],
        marks: spotlightMarks(home).inside,
      };
    });
  } finally {
    writeReport();
    if (witness) await witness.stop();
    await chrome.stop();
  }

  const failed = scenarios.filter((entry) => entry.status !== "pass");
  log(`\n${scenarios.length - failed.length}/${scenarios.length} scenarios passed`);
  if (failed.length) process.exitCode = 1;
}

main().catch((error) => {
  process.stderr.write(`\nFAILED: ${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
