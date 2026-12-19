#!/usr/bin/env node
/**
 * Browser E2E for WS-011 — View, Tab Groups: tiling the window area horizontally and
 * vertically, drag-to-split, the splitter bars, merge-all and the restored arrangement
 * (Version 26 "Tile windows horizontally or vertically", engineering-v26/pages.txt:1718-1769).
 *
 * Drives the real local full-stack preview through headless Chrome. Nothing is mocked and
 * no fixture is injected: every window is opened through the real toolbar or menu bar, every
 * tile is issued through View > Tab Groups, and every drag is a real pointer sequence. The
 * arrangement is read back from the painted shell, which is what the user sees.
 *
 * Scenarios: the untiled baseline, horizontal tiling, the panes hosting real window bodies,
 * a single-tab group painting its title bar, a tab that activates inside its own group, a
 * subsequent arrangement replacing the first, the two drag outlines (new band, merge into a
 * group), the bar resizing only the pair it divides by pointer and by keyboard, merge-all,
 * the arrangement surviving a full reload, the refusal when only one window is open, the
 * Persian right-to-left shape, and the proof that no planning write is issued.
 *
 * Usage:
 *   node e2e/ws011-tab-groups-v26.mjs
 */

import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  pinWorkspaceLanguage,
  startManagedRuntime,
} from "./preview-e2e.mjs";

const repoRoot = join(import.meta.dirname, "..", "..", "..");

/**
 * The preview serves a bundle built from the working tree, so `gitHead` only attributes the answer to a
 * commit while that tree is clean. Read before the browser starts and recorded in the artifact.
 */
function appsWebWorktreeStatus() {
  return execFileSync("git", ["status", "--porcelain", "--", "apps/web"], { cwd: repoRoot })
    .toString()
    .split(/\r?\n/)
    .filter(Boolean);
}

const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-19";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "ws011-tab-groups-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `ws011-tab-groups-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];
const screenshotDigests = {};
const writes = [];
// Carries what one scenario chose into the next, so a later drag works on the tab this run actually moved
// instead of on a hard-coded window that a different shell order would not have put where the drag expects.
const walk = {};
// Flipped for the stretch of the run in which tab groups are actually being issued, so the last scenario can
// separate a session write the shell makes on login from one a tiling command would have made.
let tilingPhase = false;
let appsWebStatusAtCapture = [];
let baseUrl = "";

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
    return details;
  } catch (error) {
    record(id, name, "fail", {
      error: String(error && error.stack ? error.stack : error),
    });
    throw error;
  }
}

/**
 * Everything the tiling plane is allowed to claim, measured from the painted page rather
 * than from the model: the host's own counts, its bands, panes and bars with their client
 * rectangles, the shell strip's survival, and the stored row.
 */
const planeProbe = `(() => {
  const rect = (node) => {
    const r = node.getBoundingClientRect();
    return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) };
  };
  /**
   * The band's or pane's share, read from whichever flex spelling the engine hands back. The product writes
   * the shorthand (style.flex = "0 1 59.40%") and reads the longhand back (style.flexBasis,
   * workspace-view.ts:915), and a serialised shorthand is not guaranteed on a node whose style came from an
   * HTML attribute, so a single-instrument reading can report nothing while the box is plainly sized. Asking
   * both and naming the one that answered keeps the share claims in scenario 09 meaningful either way.
   *
   * The digit class is spelled [0-9] rather than with a backslash-d on purpose. This body travels to
   * page.evaluate as the text of an untagged template literal, where a backslash before d collapses to the
   * letter d: the regex reaches the page missing its class, never matches a percentage, and every share
   * silently parses to the fallback. That is what made runs 50516869359 and 50518559550 report a pair of zero
   * shares on bands whose boxes were plainly 450 and 277 pixels, and the instrument selftest at boot now
   * refuses to let a broken parser certify anything.
   */
  const percentOf = (text) => Number.parseFloat(String(text).match(/([0-9.]+)%/)?.[1] ?? "NaN");
  const sizeRead = (node) => {
    const shorthand = node.style?.flex ?? "";
    const fromShorthand = percentOf(shorthand);
    if (Number.isFinite(fromShorthand)) return { flex: shorthand, share: fromShorthand, flexSource: "shorthand" };
    const basis = node.style?.flexBasis ?? "";
    const fromBasis = percentOf(basis);
    return {
      flex: basis,
      share: Number.isFinite(fromBasis) ? fromBasis : 0,
      flexSource: Number.isFinite(fromBasis) ? "longhand" : "none",
    };
  };
  const workspace = document.querySelector(".cp-workspace");
  const host = document.querySelector(".cp-tabgroup-host");
  const strip = (root) => [...root.querySelectorAll(".cp-tabgroup-tabs [data-tabgroup-tab]")].map((tab) => ({
    key: tab.dataset.tabgroupTab,
    selected: tab.getAttribute("aria-selected") === "true",
    closable: Boolean(tab.querySelector("[data-window-close]")),
  }));
  const panes = [...document.querySelectorAll(".cp-tabgroup-pane")].map((pane) => ({
    id: pane.dataset.tabgroupPane,
    band: pane.dataset.tabgroupBand,
    window: pane.dataset.tabgroupWindow,
    ...sizeRead(pane),
    drop: pane.dataset.tabgroupDrop ?? null,
    hasStrip: Boolean(pane.querySelector(".cp-tabgroup-tabs")),
    hasTitle: Boolean(pane.querySelector(".cp-tabgroup-title")),
    titleFor: pane.querySelector("[data-tabgroup-title]")?.dataset.tabgroupTab ?? null,
    tabs: strip(pane),
    stageIds: [...pane.querySelectorAll("[id^='cp-p6-module-stage'],[id^='cp-tabgroup-stage-']")].map((node) => node.id),
    gridRows: pane.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
    layoutSelector: Boolean(pane.querySelector(".cp-layout-selector-host")),
    moduleHead: (pane.querySelector(".cp-p6-module-head h1, .cp-p6-module-head h2, .cp-register-toolbar strong")?.textContent ?? "").trim(),
    rect: rect(pane),
  }));
  const ids = [...workspace.querySelectorAll("[id]")].map((node) => node.id);
  const repeated = [...new Set(ids.filter((id, index) => ids.indexOf(id) !== index))].sort();
  return {
    viewport: { w: window.innerWidth, h: window.innerHeight },
    activeMenu: workspace?.dataset.activeMenu ?? null,
    tiledMarker: workspace?.dataset.tabgroups ?? null,
    direction: workspace?.getAttribute("dir") ?? null,
    shellTabs: [...document.querySelectorAll("[data-window-tab]")].map((tab) => tab.dataset.windowTab),
    stripPresent: Boolean(document.querySelector(".cp-window-tabs")),
    hostPresent: Boolean(host),
    tiling: host?.dataset.tabgroupTiling ?? null,
    bandCount: Number(host?.dataset.tabgroupBandCount ?? -1),
    groupCount: Number(host?.dataset.tabgroupGroupCount ?? -1),
    windowCount: Number(host?.dataset.tabgroupWindowCount ?? -1),
    drop: host?.dataset.tabgroupDrop ?? null,
    hostRect: host ? rect(host) : null,
    bands: [...document.querySelectorAll(".cp-tabgroup-band")].map((band) => ({
      id: band.dataset.tabgroupBand,
      ...sizeRead(band),
      groups: band.querySelectorAll(".cp-tabgroup-pane").length,
      rect: rect(band),
    })),
    bars: [...document.querySelectorAll(".cp-tabgroup-splitter")].map((bar) => {
      const box = rect(bar);
      // A press is a coordinate, not a selector: CDP hands the browser an x/y, and whatever the browser
      // finds there answers for it. So every bar reading carries whether the bar itself is reachable at its
      // own centre, which is what separates "the product never repainted" from "the walk pressed elsewhere".
      const hit = document.elementFromPoint(box.x + Math.round(box.w / 2), box.y + Math.round(box.h / 2));
      return {
        kind: bar.dataset.tabgroupSplit,
        band: bar.dataset.tabgroupBand ?? null,
        gap: Number.parseInt(bar.dataset.tabgroupGap ?? "-1", 10),
        orientation: bar.getAttribute("aria-orientation"),
        now: Number(bar.getAttribute("aria-valuenow")),
        label: bar.getAttribute("aria-label"),
        marked: bar.hasAttribute("data-ws011-marked"),
        rect: box,
        hitBar: hit ? hit === bar || hit.closest("[data-tabgroup-split]") === bar : false,
        // No backslash here either, for the reason in percentOf above: a whitespace class would reach the page
        // as the letter s, and hitAt would name the wrong token of a class list that legitimately holds none.
        hitAt: hit ? hit.tagName + "." + String(hit.className || "").trim().split(" ")[0] : null,
      };
    }),
    panes,
    stageLookup: document.querySelectorAll("#cp-p6-module-stage").length,
    repeatedIds: repeated,
    stored: localStorage.getItem("cubi:workspace-tab-groups:" + ${JSON.stringify("preview-rps-01")}) ?? null,
  };
})()`;

/**
 * The painted box of one band, in CSS pixels. This is the size a bar is supposed to move.
 *
 * `band.share` is a CSSOM reading: it parses the inline `flex` declaration the page was written with, first
 * as the shorthand then as the longhand, and a node whose style carries no percentage reads back NaN. A walk
 * that only ever read that string could not tell "the bar never repainted" from "the string read nothing", so
 * every size claim in the resize scenarios is made on the rectangle and carries the string beside it.
 */
const bandPx = (state, index) => state?.bands?.[index]?.rect?.h ?? Number.NaN;
const bandRead = (state) => (state?.bands ?? [])
  .map((band) => `${band.id}=${band.flex || "unset"}@${band.flexSource}/${band.rect.h}px`);
const totalPx = (state) => (state?.bands ?? []).reduce((sum, band) => sum + band.rect.h, 0);
const totalShare = (state) => (state?.bands ?? []).reduce((sum, band) => sum + band.share, 0);

async function capture(page, name) {
  const file = `ws011-tab-groups-v26/${name}.png`;
  await page.screenshot(file);
  const written = join(artifactsDir, file);
  copyFileSync(written, join(evidenceDir, `${name}.png`));
  const digest = createHash("sha256").update(readFileSync(written)).digest("hex").slice(0, 16);
  const twin = Object.entries(screenshotDigests).find(([, value]) => value === digest);
  screenshots.push(`${name}.png`);
  screenshotDigests[name] = digest;
  log(`  captured ${name}.png sha256/${digest}${twin ? " = same frame as " + twin[0] : ""}`);
  return file;
}

async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  await page.waitForSelector(".persona", "persona cards");
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
  await page.click('[data-project-id="preview-rps-01"]');
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1200);
}

async function setLanguage(page, locale) {
  // The shared helper refuses to return until the document really settled on the locale, which is what the
  // right-to-left scenario needs before it measures edges.
  await pinWorkspaceLanguage(page, locale);
  await sleep(700);
}

async function openWindow(page, menuSelector, itemSelector, key) {
  await page.click(menuSelector);
  await sleep(250);
  // A toolbar button is its own menu: clicking it twice would toggle the window closed again.
  if (itemSelector !== menuSelector) await page.click(itemSelector);
  await page.waitFor(
    `document.querySelector(".cp-workspace")?.dataset.activeMenu === ${JSON.stringify(key)}`,
    `${key} window active`,
  );
  await sleep(700);
}

/** Open View > Tab Groups and click one of its three rows, the way a person does. */
async function tabGroupCommand(page, itemId) {
  const before = await page.evaluate(`(() => {
    const submenu = document.querySelector('[data-desktop-submenu="view.tab-groups"]');
    return {
      submenus: document.querySelectorAll('[data-desktop-submenu="view.tab-groups"]').length,
      rows: submenu ? [...submenu.querySelectorAll("[data-desktop-item]")].map((row) => row.dataset.desktopItem) : [],
    };
  })()`);
  assert(before.submenus === 1, `the Tab Groups submenu is present ${before.submenus} times`);
  assert(
    JSON.stringify(before.rows) === JSON.stringify(["view.tab-groups.horizontal", "view.tab-groups.vertical", "view.tab-groups.merge"]),
    `unexpected Tab Groups rows ${JSON.stringify(before.rows)}`,
  );
  await page.click('[data-desktop-menu="view"]');
  await sleep(250);
  await page.click('[data-desktop-submenu-trigger="view.tab-groups"]');
  await page.waitFor(
    `(() => { const popup = document.querySelector('[data-desktop-submenu-popup="view.tab-groups"]'); return Boolean(popup && popup.hidden === false); })()`,
    "Tab Groups submenu visible",
  );
  await page.click(`[data-desktop-item="${itemId}"]`);
  await sleep(650);
}

async function tile(page, kind, options = {}) {
  await tabGroupCommand(page, `view.tab-groups.${kind}`);
  // A refusal scenario presses a disabled row on purpose; there is no host to wait for.
  if (kind !== "merge" && options.expectTiled !== false) {
    await page.waitFor("Boolean(document.querySelector('.cp-tabgroup-host'))", "the tiling plane painted");
  }
}

/** Centre-point of the first element matching `selector`, or null. */
async function centre(page, selector) {
  return page.evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(selector)});
    if (!node) return null;
    const r = node.getBoundingClientRect();
    return { x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2) };
  })()`);
}

async function drag(page, from, to, options = {}) {
  const steps = options.steps ?? 14;
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: from.x, y: from.y, buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: from.x, y: from.y, button: "left", buttons: 1, clickCount: 1 });
  // Two samples, because two things are claimed: the outline follows the pointer while it travels, and the
  // outline at the destination is the drop Help describes (:1749-1752, :1759-1761). Sampling only partway is
  // not a drop reading - `dropTargetForTab` decides on the point under the cursor, and the last third of a
  // drag to the bottom edge is exactly where the new-band zone begins (model :532-533, TAB_GROUP_EDGE_RATIO),
  // so a mid-path probe answers for a pane the cursor was crossing on the way. The returned value is the
  // sample taken with the pointer on the destination; the en-route sample rides along as evidence.
  let enRoute = null;
  let atDestination = null;
  const path = [];
  for (let index = 1; index <= steps; index += 1) {
    const x = Math.round(from.x + ((to.x - from.x) * index) / steps);
    const y = Math.round(from.y + ((to.y - from.y) * index) / steps);
    await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "left", buttons: 1 });
    await sleep(options.stepDelay ?? 45);
    if (options.probe && index === Math.round(steps * 0.5)) enRoute = await page.evaluate(options.probe);
    if (options.probe && options.probeEvery && index < steps) path.push(await page.evaluate(options.probe));
    if (options.probe && index === steps) {
      atDestination = await page.evaluate(options.probe);
      if (options.probeEvery) path.push(atDestination);
    }
  }
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: to.x, y: to.y, button: "left", buttons: 0, clickCount: 1 });
  await sleep(options.settle ?? 700);
  if (atDestination && enRoute && atDestination !== enRoute && "drop" in atDestination) atDestination.enRoute = enRoute;
  // `probeEvery` is for the reads that need a trajectory rather than a point: a bar that repaints only on
  // release and one that never repaints look identical in a single sample.
  if (atDestination && path.length) atDestination.path = path;
  return atDestination;
}

const dropProbe = `(() => {
  const host = document.querySelector(".cp-tabgroup-host");
  const target = document.querySelector('.cp-tabgroup-pane[data-tabgroup-drop="target"]');
  const outlined = host ? getComputedStyle(host, "::after") : null;
  return {
    drop: host?.dataset.tabgroupDrop ?? null,
    targetPane: target?.dataset.tabgroupPane ?? null,
    outlineBorder: outlined && outlined.content !== "none" ? outlined.borderTopWidth + " " + outlined.borderTopStyle : null,
    outlineRect: outlined && outlined.content !== "none"
      ? { w: Math.round(parseFloat(outlined.width) || 0), h: Math.round(parseFloat(outlined.height) || 0) }
      : null,
  };
})()`;

async function main() {
  appsWebStatusAtCapture = appsWebWorktreeStatus();
  const runtime = await startManagedRuntime();
  baseUrl = runtime.baseUrl;
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(
      params.exceptionDetails?.exception?.description ??
        params.exceptionDetails?.text ??
        "unknown exception",
    );
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push(
      (params.args ?? [])
        .map((arg) => arg.value ?? arg.description ?? arg.type)
        .join(" "),
    );
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) {
      apiFailures.push({ status: params.response.status, url });
    }
  });
  // Tiling is presentation only: record every non-read request so the last scenario can
  // prove no schedule or project write was issued.
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    const method = params.request?.method ?? "GET";
    if (!url.includes("/api/")) return;
    if (method === "GET" || method === "HEAD" || method === "OPTIONS") return;
    writes.push({ method, url, at: Date.now(), duringTiling: tilingPhase });
  });

  const report = {
    contract: "cubi-tab-groups-v26.v1",
    baseUrl,
    project: PROJECT,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    help: "G57535-02 engineering-v26 pages.txt:1718-1769 (printed page 7 of 93, PDF page 36)",
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };
  const planes = {};

  try {
    assert(appsWebStatusAtCapture.length === 0,
      `apps/web was dirty when the browser started: ${JSON.stringify(appsWebStatusAtCapture)}`);
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await sleep(400);
    await loginAs(page, "Project administrator");
    await setLanguage(page, "en");
    // The instrument proves itself before it is allowed to certify the product. Every share in this walk comes
    // out of a percentage parser that lives inside a template literal handed to page.evaluate, and a template
    // eats one backslash before the regex ever sees it, which turns a digit class into a letter and a reading
    // into a silent zero. So the parser runs here against a string the product really writes and against a node
    // the engine really sizes, and the walk stops with the reason instead of reporting a zero pair on a band
    // that is plainly 450 pixels tall. Which spelling the engine serialises is recorded either way.
    const selfCheck = await page.evaluate(`(() => {
      const percentOf = (text) => Number.parseFloat(String(text).match(/([0-9.]+)%/)?.[1] ?? "NaN");
      const div = document.createElement("div");
      div.style.flex = "0 1 45.50%";
      return {
        parserFromString: percentOf("0 1 61.94%"),
        parserOnNothing: String(percentOf("")),
        cssomShorthandText: div.style.flex,
        cssomBasisText: div.style.flexBasis,
        parserFromShorthand: percentOf(div.style.flex),
        parserFromBasis: percentOf(div.style.flexBasis),
      };
    })()`);
    assert(selfCheck.parserFromString === 61.94,
      `the walk's own percentage parser reads ${JSON.stringify(selfCheck)}; no share claim in this report can be trusted`);
    assert(Number.isFinite(selfCheck.parserFromShorthand) || Number.isFinite(selfCheck.parserFromBasis),
      `neither flex spelling carries a percentage on a node the engine just sized: ${JSON.stringify(selfCheck)}`);
    report.instrument = selfCheck;

    await scenario("01", "the workspace starts untiled, with the shell's own window strip", async () => {
      const state = await page.evaluate(planeProbe);
      assert(state.stripPresent, "the shell strip is missing before any tiling");
      assert(!state.hostPresent, "a tab-group host exists before any tiling");
      assert(state.tiledMarker === null, `data-tabgroups=${state.tiledMarker} before tiling`);
      assert(state.shellTabs.length >= 2, `default windows ${JSON.stringify(state.shellTabs)}`);
      planes.untiled = state;
      await capture(page, "01-untiled");
      return { windows: state.shellTabs, active: state.activeMenu };
    });

    tilingPhase = true;
    await scenario("02", "a third window opens, so a tab group can be split off", async () => {
      await openWindow(page, '[data-desktop-menu="organization"]', '[data-desktop-item="org.resources"]', "resources");
      const state = await page.evaluate(planeProbe);
      assert(state.shellTabs.length >= 3, `tabs ${JSON.stringify(state.shellTabs)}`);
      await openWindow(page, '[data-toolbar-command="toolbar.activities-window"]', '[data-toolbar-command="toolbar.activities-window"]', "schedule");
      assert(state.activeMenu === "resources", `active window ${state.activeMenu}`);
      await tile(page, "horizontal");
      const after = await page.evaluate(planeProbe);
      assert(after.activeMenu === "schedule", `active window after reopening activities ${after.activeMenu}`);
      return { windows: after.shellTabs };
    });

    await scenario("03", "New Horizontal Tab Group stacks the area into two bands with a bar between them", async () => {
      const state = await page.evaluate(planeProbe);
      assert(state.hostPresent, "no tab-group host was painted");
      assert(state.tiling === "horizontal", `tiling ${state.tiling}`);
      assert(state.tiledMarker === "tiled", `data-tabgroups=${state.tiledMarker}`);
      assert(state.bandCount === 2 && state.bands.length === 2, `bands ${state.bandCount}/${state.bands.length}`);
      assert(state.groupCount === 2, `groups ${state.groupCount}`);
      assert(state.windowCount >= 3, `windows ${state.windowCount}`);
      assert(state.bars.length === 1 && state.bars[0].kind === "row", `bars ${JSON.stringify(state.bars.map((b) => b.kind))}`);
      assert(state.bars[0].orientation === "horizontal", "the row bar is not an accessible horizontal separator");
      // :1738-1740 - the moved tab lands in a band below the last one.
      assert(state.bands[1].rect.y > state.bands[0].rect.y, "the second band is not under the first");
      assert(state.panes.some((pane) => pane.band === state.bands[1].id && pane.window === "schedule"),
        "the moved window did not land in the lower band");
      // The shell's strip yields the area to the groups, and each tab keeps its close control.
      assert(!state.stripPresent, "the shell strip is still painted over the tiled area");
      assert(state.panes.every((pane) => pane.tabs.length === 0 || pane.tabs.every((tab) => tab.closable)),
        "a group tab lost its close control");
      planes.horizontal = state;
      await capture(page, "03-horizontal-bands");
      return {
        bands: state.bands.map((band) => ({ id: band.id, flex: band.flex, groups: band.groups })),
        bars: state.bars.map((bar) => ({ kind: bar.kind, now: bar.now })),
        panes: state.panes.map((pane) => ({ id: pane.id, band: pane.band, window: pane.window, tabs: pane.tabs.length })),
      };
    });

    await scenario("04", "each pane hosts its window's real body, and only one element answers the stage lookup", async () => {
      const state = await page.evaluate(planeProbe);
      assert(state.stageLookup === 1, `#cp-p6-module-stage appears ${state.stageLookup} times`);
      for (const pane of state.panes) {
        assert(pane.stageIds.length === 1, `pane ${pane.id} hosts ${pane.stageIds.length} stages`);
        assert(pane.rect.w > 200 && pane.rect.h > 120, `pane ${pane.id} has no painted area ${JSON.stringify(pane.rect)}`);
      }
      const schedule = state.panes.find((pane) => pane.window === "schedule");
      assert(schedule, "no pane holds the Activities window");
      assert(schedule.gridRows > 0 || schedule.layoutSelector, "the Activities pane painted no activity area");
      const other = state.panes.find((pane) => pane.window !== "schedule");
      assert(other, "the second band holds no window");
      assert(other.gridRows === 0, "the other pane is a copy of the Activities grid");
      assert(other.moduleHead.length > 0, "the other pane painted no window heading");
      // Tiling may not invent a duplicate id: the untiled page already repeats some, and the count must not grow.
      const before = planes.untiled.repeatedIds.length;
      assert(state.repeatedIds.length <= before + 0,
        `the tiling plane added duplicate ids: ${JSON.stringify(state.repeatedIds)} (untiled ${before})`);
      planes.stages = { stageLookup: state.stageLookup, repeated: state.repeatedIds.length };
      return {
        panes: state.panes.map((pane) => ({
          window: pane.window,
          stage: pane.stageIds[0],
          gridRows: pane.gridRows,
          layoutSelector: pane.layoutSelector,
          head: pane.moduleHead,
        })),
        repeatedIds: state.repeatedIds.length,
      };
    });

    await scenario("05", "a group holding one tab paints that tab's title bar, and a strip tab activates inside its group", async () => {
      const state = await page.evaluate(planeProbe);
      const single = state.panes.find((pane) => !pane.hasStrip);
      assert(single?.hasTitle, `no title bar on the single-tab pane (${JSON.stringify(state.panes.map((p) => [p.id, p.hasStrip, p.hasTitle]))})`);
      assert(single.window === "schedule" && single.titleFor === "schedule", `title bar holds ${single.titleFor}`);
      const multi = state.panes.find((pane) => pane.hasStrip);
      assert(multi && multi.tabs.length >= 2, "the first group lost its tab strip");
      assert(multi.tabs.filter((tab) => tab.selected).length === 1, "a group shows more than one selected tab");
      const idle = multi.tabs.find((tab) => !tab.selected);
      await page.click(`.cp-tabgroup-pane[data-tabgroup-pane="${multi.id}"] [data-tabgroup-tab="${idle.key}"]`);
      await sleep(650);
      const after = await page.evaluate(planeProbe);
      const afterMulti = after.panes.find((pane) => pane.id === multi.id);
      assert(afterMulti?.tabs.find((tab) => tab.key === idle.key)?.selected, `${idle.key} did not become its group's tab`);
      assert(after.activeMenu === idle.key, `the shell still believes ${after.activeMenu} is active`);
      assert(after.panes.find((pane) => pane.id === single.id)?.window === single.window,
        "activating a tab moved the window in the other group");
      await capture(page, "05-title-bar-and-strip");
      return {
        titleFor: single.titleFor,
        strip: multi.tabs.map((tab) => `${tab.key}:${tab.selected ? "on" : "off"}`),
        activated: idle.key,
      };
    });

    await scenario("06", "a subsequent arrangement replaces the first: vertical tiling divides the band it is issued in", async () => {
      // Help's procedure (engineering pages.txt:1744-1745) tiles a second window inside the band it is
      // issued in, so the split must not add a band. The window here is the strip tab scenario 05 activated,
      // which still shares its band with others - tiling the lone band-2 window would have emptied its band.
      const active = (await page.evaluate(planeProbe)).activeMenu;
      await tile(page, "vertical");
      const state = await page.evaluate(planeProbe);
      assert(state.tiling === "mixed", `tiling ${state.tiling} after both directions`);
      assert(state.bandCount === 2, `bands ${state.bandCount} - tiling vertically must not add a band`);
      assert(state.groupCount === 3, `groups ${state.groupCount}`);
      const bars = state.bars.map((bar) => bar.kind).sort();
      assert(JSON.stringify(bars) === JSON.stringify(["column", "row"]), `bars ${JSON.stringify(bars)}`);
      const column = state.bars.find((bar) => bar.kind === "column");
      assert(column.band, "the column bar does not name the band it divides");
      assert(column.orientation === "vertical", "the column bar is not an accessible vertical separator");
      const movedPane = state.panes.find((pane) => pane.window === active);
      const band = state.bands.find((entry) => entry.id === movedPane?.band);
      assert(band && band.groups === 2, `the band holds ${band?.groups} groups`);
      // :1753-1755 - the new group sits at the outer-most edge, so it is the last one painted in the band.
      const inBand = state.panes.filter((pane) => pane.band === band.id);
      assert(inBand[inBand.length - 1].id === movedPane.id, "the new group is not at the outer-most edge");
      planes.mixed = state;
      await capture(page, "06-mixed-arrangement");
      return {
        tiling: state.tiling,
        splitKey: active,
        bands: state.bands.map((entry) => ({ id: entry.id, groups: entry.groups })),
        panes: state.panes.map((pane) => ({ id: pane.id, band: pane.band, window: pane.window })),
      };
    });

    await scenario("07", "dragging a tab to the bottom edge outlines a band and lands the window there", async () => {
      let before = await page.evaluate(planeProbe);
      // Scenarios 05 and 06 can leave every window alone in its group, and a single-tab group paints a title
      // bar instead of a strip (:1730-1732), so there may be nothing with two tabs to pull one from. Help's
      // procedure drags a tab, so the fixture opens one more window first: a window opened while the area is
      // tiled joins the group on screen rather than adding a band, which restores a strip and leaves the
      // arrangement the drag is measured against.
      if (!before.panes.some((pane) => pane.tabs.length >= 2)) {
        const button = '[data-toolbar-command="toolbar.documents-window"]';
        await openWindow(page, button, button, "documents");
        before = await page.evaluate(planeProbe);
      }
      // Take a tab from a group that has more than one, so the group it leaves survives and the counts below
      // measure exactly the band the drop adds.
      const donor = before.panes.find((pane) => pane.tabs.length >= 2);
      assert(donor, `no group with a strip to drag from ${JSON.stringify(before.panes.map((p) => [p.id, p.tabs.length]))}`);
      const dragKey = donor.tabs[0].key;
      const source = await centre(page, `.cp-tabgroup-pane[data-tabgroup-pane="${donor.id}"] [data-tabgroup-tab="${dragKey}"]`);
      assert(source, `no painted ${dragKey} tab to drag`);
      const host = before.hostRect;
      assert(host, "no tiling host to drag inside");
      const mid = await drag(
        page,
        source,
        { x: Math.round(host.x + host.w * 0.5), y: host.y + host.h - 6 },
        { probe: dropProbe },
      );
      assert(mid?.drop === "new-band", `the drag outlined ${mid?.drop} instead of a new band`);
      assert(mid?.outlineRect && mid.outlineRect.h > 20, `no rectangular outline was painted ${JSON.stringify(mid)}`);
      const state = await page.evaluate(planeProbe);
      assert(state.bandCount === before.bandCount + 1 && state.bands.length === before.bands.length + 1,
        `bands ${before.bandCount} -> ${state.bandCount}/${state.bands.length} after the drop`);
      assert(state.groupCount === before.groupCount + 1, `groups ${before.groupCount} -> ${state.groupCount} after the drop`);
      // :1738-1740 — the band the tab was dragged into is the one under the last one.
      const landedBand = state.bands[state.bands.length - 1];
      const landed = state.panes.filter((pane) => pane.band === landedBand.id);
      assert(landed.length === 1 && landed[0].window === dragKey,
        `the lower band ${landedBand?.id} holds ${JSON.stringify(landed.map((p) => p.window))}`);
      assert(landedBand.rect.y > state.bands[0].rect.y, "the new band is not the bottom one");
      assert(state.bars.filter((bar) => bar.kind === "row").length === state.bandCount - 1,
        "the bands are not divided by one bar each");
      walk.droppedKey = dragKey;
      walk.droppedBand = landedBand.id;
      await capture(page, "07-drag-to-new-band");
      return { midDrop: mid?.drop, outline: mid?.outlineRect, key: dragKey, bands: state.bands.map((b) => b.id), windows: state.panes.map((p) => p.window) };
    });

    await scenario("08", "dragging a tab onto another group outlines that group and puts the tab under its title bar", async () => {
      const state = await page.evaluate(planeProbe);
      const droppedKey = walk.droppedKey;
      const source = state.panes.find((pane) => pane.window === droppedKey);
      assert(source && source.band === walk.droppedBand,
        `no lone pane for ${droppedKey}: ${JSON.stringify(state.panes.map((p) => [p.id, p.window, p.band]))}`);
      // :1759-1761 — the drop joins the group it lands on. The target has to be a group the tab is not in, and
      // it has to sit clear of the area's edge bands, or the same drag would outline a new band instead.
      const target = state.panes
        .filter((pane) => pane.band !== source.band)
        .sort((a, b) => a.rect.y - b.rect.y)[0];
      assert(target, `no pane in another band to merge into (bands ${JSON.stringify(state.bands.map((b) => b.id))})`);
      const from = await centre(
        page,
        `.cp-tabgroup-pane[data-tabgroup-pane="${source.id}"] .cp-tabgroup-title, ` +
          `.cp-tabgroup-pane[data-tabgroup-pane="${source.id}"] [data-tabgroup-tab]`,
      );
      assert(from, "the dragged tab has no painted position");
      const mid = await drag(
        page,
        from,
        { x: Math.round(target.rect.x + target.rect.w / 2), y: Math.round(target.rect.y + target.rect.h * 0.3) },
        { probe: dropProbe },
      );
      assert(mid?.drop === "merge-into", `the drag outlined ${mid?.drop} instead of a group`);
      assert(mid?.targetPane === target.id, `the outline was drawn on ${mid?.targetPane}`);
      const after = await page.evaluate(planeProbe);
      const merged = after.panes.find((pane) => pane.id === target.id);
      assert(merged?.tabs.some((tab) => tab.key === droppedKey), `${target.id} did not take the tab under its own tabs`);
      assert(merged.window === target.window, `${target.id} switched away from the window it was showing`);
      assert(!after.panes.some((pane) => pane.id === source.id), `${source.id} survived the merge`);
      assert(!after.panes.some((pane) => pane.band === source.band),
        `band ${source.band} survived with no group in it (${JSON.stringify(after.panes.map((p) => [p.id, p.band]))})`);
      assert(after.groupCount === state.groupCount - 1, `groups ${state.groupCount} -> ${after.groupCount}`);
      await capture(page, "08-merge-into-group");
      return {
        midDrop: mid?.drop,
        outlined: mid?.targetPane,
        groups: after.groupCount,
        tabs: merged.tabs.map((tab) => tab.key),
      };
    });

    await scenario("09", "the bar between two bands resizes only the pair it divides", async () => {
      const first = await page.evaluate(planeProbe);
      const wanted = first.bars.find((bar) => bar.kind === "row");
      assert(wanted, "no row bar to drag");
      const gap = wanted.gap;
      // A press is a coordinate the browser hit-tests, not a selector the app resolves, so the bar has to be
      // under the point the walk presses. Centring it in the viewport first keeps a folded bar from turning a
      // product reading into a page-geometry one, and the re-probe is what the drag is aimed by (:1766-1768).
      await page.evaluate(`(() => {
        const bar = document.querySelector('.cp-tabgroup-splitter-row[data-tabgroup-gap="${gap}"]');
        bar?.scrollIntoView({ block: "center", inline: "center" });
      })()`);
      await sleep(300);
      const before = await page.evaluate(planeProbe);
      const row = before.bars.find((bar) => bar.kind === "row" && bar.gap === gap);
      assert(row, "the row bar lost its gap across the scroll");
      // Three readings decide where a red belongs. `hitBar`/`hitAt` say whether a press can reach the bar at
      // its own centre at all. The counter says whether the browser kept delivering the drag to the node the
      // product listens on - the bar itself, after the capture at workspace-view.ts:991 and :996. And
      // `marked` says whether that node survived: a re-render that replaces it mid-drag takes its listeners
      // with it, which would stop the repaint without the product being wrong about the pair.
      const armed = await page.evaluate(`(() => {
        const bar = document.querySelector('.cp-tabgroup-splitter-row[data-tabgroup-gap="${gap}"]');
        if (!bar) return false;
        bar.setAttribute("data-ws011-marked", "1");
        window.__ws011Moves = { all: 0, onBar: 0 };
        document.addEventListener("pointermove", (event) => {
          const counter = window.__ws011Moves;
          if (!counter) return;
          counter.all += 1;
          if (event.target === bar) counter.onBar += 1;
        }, true);
        return true;
      })()`);
      assert(armed, "the row bar vanished before the drag could be armed");
      // :1766-1768 — the bar moves the two regions it sits between. A neighbour bar that shares one of those
      // regions legitimately re-reads its own pair, so the proof is painted sizes: everything outside the
      // pair untouched, the pair's combined share kept, and the whole area still 100.
      const pairOf = (state) => state.bands.slice(gap, gap + 2).reduce((sum, band) => sum + band.share, 0);
      const outsideOf = (state) => state.bands
        .filter((_, index) => index < gap || index > gap + 1)
        .map((band) => `${band.id}:${band.share}`);
      const beforePair = pairOf(before);
      const beforeOutside = outsideOf(before);
      const beforeTotal = before.bands.reduce((sum, band) => sum + band.share, 0);
      const columnsBefore = before.bars.filter((bar) => bar.kind === "column").map((bar) => `${bar.band}:${bar.gap}:${bar.now}`);
      const mid = await drag(
        page,
        { x: row.rect.x + Math.round(row.rect.w / 2), y: row.rect.y + Math.round(row.rect.h / 2) },
        { x: row.rect.x + Math.round(row.rect.w / 2), y: row.rect.y + 90 },
        { steps: 10, settle: 800, probe: planeProbe, probeEvery: true },
      );
      const instrument = await page.evaluate(`(() => {
        const reading = {
          moves: window.__ws011Moves ?? null,
          marked: Boolean(document.querySelector('.cp-tabgroup-splitter-row[data-tabgroup-gap="${gap}"]')?.hasAttribute("data-ws011-marked")),
        };
        delete window.__ws011Moves;
        return reading;
      })()`);
      const grew = (mid?.bands[gap]?.share ?? Number.NaN) - (before.bands[gap]?.share ?? Number.NaN);
      // The claim is about the page: the band above the bar got taller while the pointer travelled. The
      // parsed share rides along as a reading, not as the proof, because a share of 0 can be either an
      // unpainted page or a string the page never accepted, and only the box tells those apart.
      const grewPx = bandPx(mid, gap) - bandPx(before, gap);
      const diagnosis = `grewPx=${grewPx} grew=${grew} press=${row.rect.x + Math.round(row.rect.w / 2)},${row.rect.y + Math.round(row.rect.h / 2)}`
        + ` barRect=${JSON.stringify(row.rect)} hitBar=${row.hitBar} hitAt=${row.hitAt}`
        + ` viewport=${JSON.stringify(before.viewport)} delivered=${JSON.stringify(instrument.moves)}`
        + ` barSurvived=${instrument.marked} steps=${JSON.stringify((mid?.path ?? []).map((step) => step.bands[gap]?.share))}`
        + ` stepPx=${JSON.stringify((mid?.path ?? []).map((step) => bandPx(step, gap)))}`
        + ` bandShares=${JSON.stringify(before.bands.map((band) => `${band.id}:${band.share}`))}`
        + ` beforeReads=${JSON.stringify(bandRead(before))} midReads=${JSON.stringify(bandRead(mid))}`;
      assert(bandPx(before, gap) > 0, `the band the bar divides has no painted height (${diagnosis})`);
      assert(Number.isFinite(grewPx) && grewPx >= 20, `the bar did not repaint while the pointer moved (${diagnosis})`);
      const state = await page.evaluate(planeProbe);
      const movedBar = state.bars.find((bar) => bar.kind === "row" && bar.gap === gap);
      assert(movedBar, "the bar vanished after the drag");
      // The share claims below only mean something when the page actually reported an inline size. An
      // unparsable string used to default to 0, which made a pair difference look conserved precisely
      // because nothing was being measured; scenario 09 now records which spelling answered (flexSource) and
      // refuses a dead instrument instead of passing on it.
      assert(Number.isFinite(totalShare(before)) && totalShare(before) > 0,
        `the bands reported no inline size to divide (${JSON.stringify(bandRead(before))})`);
      assert(Number.isFinite(totalShare(state)) && totalShare(state) > 0,
        `the bands reported no inline size after the drag (${JSON.stringify(bandRead(state))})`);
      assert(movedBar.now > row.now, `the dragged bar still reports ${movedBar.now} (was ${row.now})`);
      assert(Math.abs(movedBar.now - row.now) >= 10, "the drag did not travel far enough to prove a resize");
      assert(Math.abs(pairOf(state) - beforePair) < 0.5,
        `the pair changed size: ${beforePair} -> ${pairOf(state)}`);
      assert(JSON.stringify(outsideOf(state)) === JSON.stringify(beforeOutside),
        `a band outside the pair moved: ${JSON.stringify(beforeOutside)} -> ${JSON.stringify(outsideOf(state))}`);
      assert(Math.abs(state.bands.reduce((sum, band) => sum + band.share, 0) - beforeTotal) < 0.5,
        "the bands no longer divide the same area");
      assert(JSON.stringify(state.bars.filter((bar) => bar.kind === "column").map((bar) => `${bar.band}:${bar.gap}:${bar.now}`))
        === JSON.stringify(columnsBefore), "a column bar changed with a row drag");
      // The band under the bar is the one that grew, by the same amount the one below it lost. The difference
      // carries the sign, not the sum: a trade of 50 -> 59.4 / 50 -> 40.6 is +9.4 against -9.4, so summing
      // the two terms measures twice the growth and only ever passes on a reading of nothing.
      assert(Math.abs((state.bands[gap].share - before.bands[gap].share) - (before.bands[gap + 1].share - state.bands[gap + 1].share)) < 0.5,
        `the two sides of the pair did not trade space (${JSON.stringify(bandRead(before))} -> ${JSON.stringify(bandRead(state))})`);
      // The same three claims measured on painted boxes, so a green states what the page looks like and not
      // only what its style attribute says: the area is undivided and unborrowed elsewhere.
      assert(Math.abs(totalPx(state) - totalPx(before)) <= 2,
        `the bands no longer fill the same height: ${totalPx(before)} -> ${totalPx(state)}`);
      const outsidePxBefore = before.bands.filter((_, index) => index < gap || index > gap + 1).map((band) => band.rect.h);
      const outsidePxAfter = state.bands.filter((_, index) => index < gap || index > gap + 1).map((band) => band.rect.h);
      assert(JSON.stringify(outsidePxBefore) === JSON.stringify(outsidePxAfter),
        `a band outside the pair moved in pixels: ${JSON.stringify(outsidePxBefore)} -> ${JSON.stringify(outsidePxAfter)}`);
      assert(Math.abs((bandPx(state, gap) - bandPx(before, gap)) - (bandPx(before, gap + 1) - bandPx(state, gap + 1))) <= 2,
        `the pair traded boxes unevenly: ${bandPx(before, gap)}+${bandPx(before, gap + 1)} -> ${bandPx(state, gap)}+${bandPx(state, gap + 1)}`
        + ` (${JSON.stringify(bandRead(state))})`);
      await capture(page, "09-splitter-resized");
      return {
        before: row.now,
        after: movedBar.now,
        bands: state.bands.map((band) => band.share),
        bandPx: state.bands.map((band) => band.rect.h),
        pair: pairOf(state),
        // The walk carries what the instrument measured, so a green here is a recorded reading and a red is
        // a diagnosis rather than a bare message.
        repaint: {
          grew,
          grewPx,
          hitBar: row.hitBar,
          delivered: instrument.moves,
          barSurvived: instrument.marked,
          reads: bandRead(state),
        },
        steps: (mid?.path ?? []).map((step) => step.bands[gap]?.share),
        stepPx: (mid?.path ?? []).map((step) => bandPx(step, gap)),
      };
    });

    await scenario("10", "the keyboard steps the same bar, and the store keeps the size", async () => {
      const before = await page.evaluate(planeProbe);
      const row = before.bars.find((bar) => bar.kind === "row");
      const storedBefore = JSON.parse(before.stored ?? "null");
      assert(row && storedBefore, "no bar or stored arrangement to step");
      // A real key event on the focused separator: the shell's keydown delegation does the stepping.
      // Focus is asked for and measured apart from the keystroke, because the step writes the arrangement, the
      // app re-renders the tiling plane, and that render can hand back a different bar node. Both halves are
      // the bar's promise: a keyboard user can put the caret on the separator and move the pair, and the caret
      // is still there for the next arrow. The second reading below is what pins the second half.
      const press = (k) => page.evaluate(`(() => {
        const bar = document.querySelector('.cp-tabgroup-splitter[data-tabgroup-split="row"]');
        if (!bar) return { found: false };
        const beforeNow = Number(bar.getAttribute("aria-valuenow"));
        bar.focus();
        const tookFocus = document.activeElement === bar;
        bar.dispatchEvent(new KeyboardEvent("keydown", { key: ${JSON.stringify(k)}, bubbles: true, cancelable: true }));
        const live = document.querySelector('.cp-tabgroup-splitter[data-tabgroup-split="row"]');
        return {
          found: true,
          tookFocus,
          barSurvived: bar === live && bar.isConnected,
          beforeNow,
          afterNow: Number(live?.getAttribute("aria-valuenow") ?? Number.NaN),
          activeAfterKey: String((document.activeElement && (document.activeElement.className || document.activeElement.tagName)) || "none"),
        };
      })()`);
      const stepped = await press("ArrowDown");
      assert(stepped.found, "no row separator exists to step");
      assert(stepped.tookFocus, `the separator bar cannot take focus (${JSON.stringify(stepped)})`);
      assert(stepped.afterNow > stepped.beforeNow,
        `ArrowDown on the focused bar left it at ${stepped.afterNow} (was ${stepped.beforeNow}, ${JSON.stringify(stepped)})`);
      // The claim a keyboard user really makes is the second one: focus the bar once, then press the arrow
      // again without anyone touching focus. Run 50522185773 measured the opposite - the first step's
      // re-render handed `document.activeElement` to BODY, so a second arrow from the page's own focus went
      // nowhere. This reading dispatches on whatever holds focus and refuses a step that needed a fresh focus.
      const pressActive = (k) => page.evaluate(`(() => {
        const held = document.activeElement;
        const holder = String((held && (held.className || held.tagName)) || "none");
        const onBar = Boolean(held && held.matches && held.matches("[data-tabgroup-split]"));
        if (!onBar) return { onBar, holder, beforeNow: Number.NaN, afterNow: Number.NaN, stillFocused: false };
        const beforeNow = Number(held.getAttribute("aria-valuenow"));
        held.dispatchEvent(new KeyboardEvent("keydown", { key: ${JSON.stringify(k)}, bubbles: true, cancelable: true }));
        const live = document.querySelector('.cp-tabgroup-splitter[data-tabgroup-split="row"]');
        return {
          onBar,
          holder,
          beforeNow,
          afterNow: Number(live?.getAttribute("aria-valuenow") ?? Number.NaN),
          stillFocused: document.activeElement === live && live.isConnected,
        };
      })()`);
      const second = await pressActive("ArrowDown");
      assert(second.onBar,
        `the bar no longer holds focus after a step (active element is ${second.holder}); ${JSON.stringify(stepped)}`);
      assert(second.afterNow > second.beforeNow,
        `a second arrow from the focused bar left it at ${second.afterNow} (was ${second.beforeNow})`);
      assert(second.stillFocused, `the second step threw focus again: ${JSON.stringify(second)}`);
      await sleep(500);
      const after = await page.evaluate(planeProbe);
      const bar = after.bars.find((entry) => entry.kind === "row" && entry.gap === row.gap);
      assert(bar.now > row.now, `ArrowDown left the height at ${bar.now} (was ${row.now})`);
      // Painted height, for the same reason scenario 09 measures it: the keyboard step has to move the band
      // the page shows, not only the number in its style attribute.
      assert(bandPx(after, 0) > bandPx(before, 0),
        `the band did not repaint with the stepped height (${JSON.stringify(bandRead(before))} -> ${JSON.stringify(bandRead(after))})`);
      assert(Math.abs(bar.now - (row.now + 4)) <= 1, `two steps moved the bar by ${bar.now - row.now}, not 4`);
      await press("Home");
      await sleep(450);
      const home = await page.evaluate(planeProbe);
      assert(home.bars.find((entry) => entry.kind === "row").now === 50, "Home did not return the bar to the default split");
      const stored = JSON.parse(home.stored ?? "null");
      assert(stored, "no arrangement row was stored");
      assert(JSON.stringify(stored) !== JSON.stringify(storedBefore), "the stepped size never reached the store");
      return {
        steppedTo: bar.now,
        homeTo: home.bars.find((entry) => entry.kind === "row").now,
        steppedPx: [bandPx(before, 0), bandPx(after, 0)],
        // Whether the step's render kept the bar node itself, and what held focus when it was done: the second
        // arrow above is only meaningful while the bar is the focused node, so these are asserted, not noted.
        focusKept: stepped.barSurvived,
        activeAfterKey: stepped.activeAfterKey,
        secondStep: second,
        bandReads: bandRead(after),
        stored,
      };
    });

    await scenario("11", "the arrangement, its sizes and its active tabs survive a full reload", async () => {
      const before = await page.evaluate(planeProbe);
      assert(before.hostPresent, "nothing was tiled before the reload");
      const groupsBefore = before.groupCount;
      await page.reload(".cp-tabgroup-host", "reload onto the tiled area");
      // The window on screen before the reload is whichever one the last gesture activated, and the activity
      // grid paints only when that is Activities, so the reload wait belongs to the tiling plane itself: the
      // host back with one surface per stored group and each surface holding its window's stage node.
      // Written as one template literal rather than four concatenated fragments: the harness gate
      // `e2e/harness-selectors.test.mjs:415-429` reads the FIRST literal handed to `waitFor` to prove the arrow
      // is called rather than passed, and a fragment ends mid-expression, so the concatenation read as a bug.
      await page.waitFor(
        `(() => {
          const host = document.querySelector(".cp-tabgroup-host");
          if (!host) return false;
          const surfaces = [...host.querySelectorAll(".cp-tabgroup-surface[data-active-menu]")];
          return surfaces.length === ${groupsBefore}
            && surfaces.every((surface) => surface.querySelector("[data-tabgroup-menu]"));
        })()`,
        "the tiled area came back with a body in every group",
      );
      await sleep(1500);
      const after = await page.evaluate(planeProbe);
      assert(after.hostPresent, "the tiling plane did not come back after the reload");
      assert(after.tiling === before.tiling, `tiling ${before.tiling} -> ${after.tiling}`);
      assert(after.bandCount === before.bandCount && after.groupCount === before.groupCount,
        `shape ${before.bandCount}/${before.groupCount} -> ${after.bandCount}/${after.groupCount}`);
      assert(JSON.stringify(after.bands.map((b) => b.flex)) === JSON.stringify(before.bands.map((b) => b.flex)),
        `band sizes ${JSON.stringify(before.bands.map((b) => b.flex))} -> ${JSON.stringify(after.bands.map((b) => b.flex))}`);
      assert(JSON.stringify(after.panes.map((p) => [p.id, p.band, p.window])) === JSON.stringify(before.panes.map((p) => [p.id, p.band, p.window])),
        "the groups or their windows came back in a different shape");
      assert(after.activeMenu === before.activeMenu, `active window ${before.activeMenu} -> ${after.activeMenu}`);
      await capture(page, "11-restored-after-reload");
      return { tiling: after.tiling, bands: after.bandCount, groups: after.groupCount, active: after.activeMenu };
    });

    await scenario("12", "Merge all Tab Groups returns the windows to one group and gives the strip back", async () => {
      const tiled = await page.evaluate(planeProbe);
      assert(tiled.hostPresent, "nothing was tiled before the merge");
      // Every tab in every group's strip, plus each single-tab group's own window: exactly what the shell
      // strip has to hand back (:1762-1763 — merging returns the windows, it does not close them).
      const grouped = [...new Set(tiled.panes.flatMap((pane) => [...pane.tabs.map((tab) => tab.key), pane.window]))];
      await tile(page, "merge");
      const state = await page.evaluate(planeProbe);
      assert(!state.hostPresent, "the tiling plane survived the merge");
      assert(state.tiledMarker === null, `data-tabgroups=${state.tiledMarker} after the merge`);
      assert(state.stripPresent, "the shell strip did not return");
      for (const key of grouped) {
        assert(state.shellTabs.includes(key), `${key} was lost by the merge: ${JSON.stringify(state.shellTabs)}`);
      }
      assert(state.shellTabs.length === grouped.length,
        `strip ${JSON.stringify(state.shellTabs)} vs ${JSON.stringify(grouped)} grouped windows`);
      assert(state.stored === null, `a merged arrangement is still stored: ${state.stored}`);
      await capture(page, "12-merged-back-to-one");
      tilingPhase = false;
      return { windows: state.shellTabs, active: state.activeMenu };
    });

    await scenario("13", "with one window open the tile rows are refused, with Help's reason, and nothing tiles", async () => {
      for (;;) {
        const state = await page.evaluate(planeProbe);
        if (state.shellTabs.length <= 1) break;
        const victim = state.shellTabs.find((key) => key !== state.activeMenu) ?? state.shellTabs[0];
        await page.click(`[data-window-close="${victim}"]`);
        await sleep(450);
      }
      const single = await page.evaluate(planeProbe);
      assert(single.shellTabs.length === 1, `windows still open ${JSON.stringify(single.shellTabs)}`);
      const rows = await page.evaluate(`(() => {
        const submenu = document.querySelector('[data-desktop-submenu="view.tab-groups"]');
        return [...submenu.querySelectorAll("[data-desktop-item]")].map((row) => ({
          id: row.dataset.desktopItem,
          disabled: row.disabled === true || row.getAttribute("aria-disabled") === "true",
          reason: row.getAttribute("title") ?? "",
        }));
      })()`);
      const tileRows = rows.filter((row) => row.id !== "view.tab-groups.merge");
      assert(tileRows.length === 2 && tileRows.every((row) => row.disabled), `tile rows enabled with one window: ${JSON.stringify(rows)}`);
      assert(tileRows.every((row) => /another window/i.test(row.reason)), `tile reasons ${JSON.stringify(tileRows.map((row) => row.reason))}`);
      const merge = rows.find((row) => row.id === "view.tab-groups.merge");
      assert(merge.disabled && /not tiled/i.test(merge.reason), `merge row ${JSON.stringify(merge)}`);
      await tile(page, "horizontal", { expectTiled: false });
      const after = await page.evaluate(planeProbe);
      assert(!after.hostPresent, "the area tiled from a single window");
      assert(after.stripPresent, "the strip left the page even though nothing tiled");
      await capture(page, "13-refused-with-one-window");
      return { windows: after.shellTabs, rows };
    });

    await scenario("14", "in a Persian workspace the bar and the new group follow the writing direction", async () => {
      await openWindow(page, '[data-desktop-menu="organization"]', '[data-desktop-item="org.resources"]', "resources");
      await openWindow(page, '[data-desktop-menu="organization"]', '[data-desktop-item="org.calendars"]', "calendars");
      await setLanguage(page, "fa");
      await openWindow(page, '[data-toolbar-command="toolbar.activities-window"]', '[data-toolbar-command="toolbar.activities-window"]', "schedule");
      await tile(page, "vertical");
      const state = await page.evaluate(planeProbe);
      assert(state.direction === "rtl", `direction ${state.direction}`);
      assert(state.tiling === "vertical", `tiling ${state.tiling}`);
      assert(state.bars.every((bar) => /گروه‌های زبانه/.test(bar.label ?? "")), `bar labels ${JSON.stringify(state.bars.map((b) => b.label))}`);
      const titles = state.panes.map((pane) => pane.hasTitle);
      assert(titles.includes(true), "no single-tab group painted a title bar");
      // :1753-1755 - the outer-most edge of a right-to-left band is its left edge.
      const moved = state.panes.find((pane) => pane.window === "schedule");
      const others = state.panes.filter((pane) => pane.band === moved.band && pane.id !== moved.id);
      assert(others.every((pane) => pane.rect.x > moved.rect.x),
        `the new group is not at the left-most edge ${JSON.stringify(state.panes.map((p) => [p.window, p.rect.x]))}`);
      // Run 50522185773 pulled the tab out of the group the menu tile had just emptied, which measures a
      // reorder and not a split: detaching a lone window from its own group and re-appending it leaves the
      // count where it was, so the leg failed on "groups 2 -> 2" while the product had done the drag rightly.
      // Help :1756-1761 describes pulling a tab out of a group, so the donor has to be a group with a strip.
      let before = state;
      if (!before.panes.some((pane) => pane.tabs.length >= 2)) {
        const button = '[data-toolbar-command="toolbar.documents-window"]';
        await openWindow(page, button, button, "documents");
        before = await page.evaluate(planeProbe);
      }
      const donor = before.panes.find((pane) => pane.tabs.length >= 2);
      assert(donor, `no group with a strip to drag from ${JSON.stringify(before.panes.map((p) => [p.id, p.tabs.length]))}`);
      const dragKey = donor.tabs[0].key;
      const source = await centre(page, `.cp-tabgroup-pane[data-tabgroup-pane="${donor.id}"] [data-tabgroup-tab="${dragKey}"]`);
      assert(source, `no painted ${dragKey} tab to drag`);
      const outlineProbe = await drag(
        page,
        source,
        { x: before.hostRect.x + 6, y: Math.round(before.hostRect.y + before.hostRect.h / 2) },
        { probe: dropProbe, steps: 10 },
      );
      assert(outlineProbe?.drop === "new-column", `a right-to-left edge drag outlined ${outlineProbe?.drop}`);
      assert(outlineProbe?.outlineRect && outlineProbe.outlineRect.w > 20,
        `no rectangular outline was painted for the left edge ${JSON.stringify(outlineProbe)}`);
      const after = await page.evaluate(planeProbe);
      assert(after.groupCount === before.groupCount + 1, `groups ${before.groupCount} -> ${after.groupCount} after the right-to-left drop`);
      assert(after.bars.filter((bar) => bar.kind === "column").length ===
        before.bars.filter((bar) => bar.kind === "column").length + 1,
        `the new group has no bar beside it (columns ${before.bars.filter((b) => b.kind === "column").length} -> ${after.bars.filter((b) => b.kind === "column").length})`);
      // The group the drop made holds only the dragged window, and in a right-to-left band the group made last
      // is the one furthest left, which is the "outer-most side of the screen" of :1756-1761.
      const landed = after.panes.filter((pane) => pane.window === dragKey);
      assert(landed.length === 1 && landed[0].band === donor.band,
        `${dragKey} did not land in one group inside band ${donor.band}: ${JSON.stringify(after.panes.map((p) => [p.id, p.window, p.band]))}`);
      const beside = after.panes.filter((pane) => pane.band === landed[0].band && pane.id !== landed[0].id);
      assert(beside.every((pane) => pane.rect.x > landed[0].rect.x),
        `the dropped group is not the left-most in its band ${JSON.stringify(after.panes.map((p) => [p.window, p.rect.x]))}`);
      await capture(page, "14-persian-rtl-tiling");
      return {
        direction: before.direction,
        barLabel: before.bars[0]?.label,
        panes: before.panes.map((pane) => ({ window: pane.window, x: pane.rect.x })),
        drop: outlineProbe?.drop,
        outline: outlineProbe?.outlineRect,
        dragged: dragKey,
        groups: `${before.groupCount} -> ${after.groupCount}`,
        landedX: landed[0]?.rect.x,
        columns: after.bars.filter((bar) => bar.kind === "column").length,
      };
    });

    await scenario("15", "no request is issued while windows are tiled", async () => {
      const during = writes.filter((item) => item.duringTiling);
      const sessionOpens = writes.filter((item) => /\/api\/projects\/[^/]+\/open$/.test(item.url));
      const plannedWrites = during.filter((item) => !sessionOpens.includes(item));
      assert(
        plannedWrites.length === 0,
        `tiling issued writes ${JSON.stringify(plannedWrites.map((item) => `${item.method} ${item.url}`))}`,
      );
      return {
        writes: writes.length,
        duringTiling: during.length,
        sessionOpens: sessionOpens.length,
        all: writes.map((item) => `${item.method} ${item.url}`),
      };
    });

    report.planes = {
      untiled: { bands: 0, groups: 0, windows: planes.untiled?.shellTabs.length ?? 0 },
      horizontal: planes.horizontal?.bandCount,
      mixed: { bands: planes.mixed?.bandCount, groups: planes.mixed?.groupCount },
      stageLookup: planes.stages?.stageLookup,
      repeatedIds: planes.stages?.repeated,
    };
    return report;
  } finally {
    report.finishedAt = new Date().toISOString();
    report.status = scenarios.some((item) => item.status === "fail") ? "failed" : "passed";
    report.passed = scenarios.filter((item) => item.status === "pass").length;
    report.failed = scenarios.filter((item) => item.status !== "pass").length;
    report.writes = writes;
    report.screenshotDigests = screenshotDigests;
    report.duplicateFrames = screenshots.length - new Set(Object.values(screenshotDigests)).size;
    report.appsWebStatusAtCapture = appsWebStatusAtCapture;
    const json = JSON.stringify(report, null, 2);
    // Two homes for one report, the way the other CI-certified witnesses do it (apply-actuals-v26.mjs:71-72):
    // docs/workspace/evidence keeps the dated bundle the matrix row points at, and apps/web/e2e/artifacts is
    // where .github/workflows/line5-browser-witness.yml's verdict step looks. Writing only the first made a
    // green run unjudgeable in Actions ("VERDICT refused reason=no_evidence_json").
    const artifactFile = join(outDir, "ws011-tab-groups-v26.json");
    const reportFile = join(evidenceDir, "ws011-tab-groups-v26.json");
    writeFileSync(artifactFile, json);
    writeFileSync(reportFile, json);
    log(`\nEvidence: ${reportFile} (also ${artifactFile})`);
    log(
      `status ${report.status} passed ${report.passed} failed ${report.failed} scenarios ${scenarios.length} ` +
        `writes ${writes.length} exceptions ${exceptions.length} consoleErrors ${consoleErrors.length} ` +
        `5xx ${apiFailures.length} dirty ${appsWebStatusAtCapture.length} duplicateFrames ${report.duplicateFrames}`,
    );
    log(`Screenshots: ${screenshots.length}`);
    page.cdp.close();
    await chrome.stop();
    await runtime.stop();
  }
}

main()
  .then((report) => {
    if (report && report.status !== "passed") process.exitCode = 1;
  })
  .catch((error) => {
    process.stderr.write(`\nE2E FAILED: ${error?.stack ?? error}\n`);
    process.exitCode = 1;
  });
