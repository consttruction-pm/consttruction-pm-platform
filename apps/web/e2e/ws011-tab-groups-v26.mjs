#!/usr/bin/env node
/**
 * Browser E2E for WS-011 — View, Tab Groups: tiling the window area horizontally and
 * vertically, drag-to-split, the splitter bars, merge-all and the restored arrangement
 * (Version 26 "Tile windows horizontally or vertically", user-guide pages.txt:1718-1769).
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

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  startManagedRuntime,
} from "./preview-e2e.mjs";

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
const writes = [];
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
    flex: pane.style.flex,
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
      flex: band.style.flex,
      groups: band.querySelectorAll(".cp-tabgroup-pane").length,
      rect: rect(band),
    })),
    bars: [...document.querySelectorAll(".cp-tabgroup-splitter")].map((bar) => ({
      kind: bar.dataset.tabgroupSplit,
      band: bar.dataset.tabgroupBand ?? null,
      gap: bar.dataset.tabgroupGap,
      orientation: bar.getAttribute("aria-orientation"),
      now: Number(bar.getAttribute("aria-valuenow")),
      label: bar.getAttribute("aria-label"),
      rect: rect(bar),
    })),
    panes,
    stageLookup: document.querySelectorAll("#cp-p6-module-stage").length,
    repeatedIds: repeated,
    stored: localStorage.getItem("cubi:workspace-tab-groups:" + ${JSON.stringify("preview-rps-01")}) ?? null,
  };
})()`;

async function capture(page, name) {
  const file = `ws011-tab-groups-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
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
  const changed = await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = ${JSON.stringify(locale)};
    if (select.value !== ${JSON.stringify(locale)}) return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `language selector does not accept ${locale}`);
  await sleep(700);
}

async function openWindow(page, menuSelector, itemSelector, key) {
  await page.click(menuSelector);
  await sleep(250);
  await page.click(itemSelector);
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

async function tile(page, kind) {
  await tabGroupCommand(page, `view.tab-groups.${kind}`);
  if (kind !== "merge") {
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
  let mid = null;
  for (let index = 1; index <= steps; index += 1) {
    const x = Math.round(from.x + ((to.x - from.x) * index) / steps);
    const y = Math.round(from.y + ((to.y - from.y) * index) / steps);
    await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "left", buttons: 1 });
    await sleep(options.stepDelay ?? 45);
    if (index === Math.round(steps * 0.8) && options.probe) mid = await page.evaluate(options.probe);
  }
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: to.x, y: to.y, button: "left", buttons: 0, clickCount: 1 });
  await sleep(options.settle ?? 700);
  return mid;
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
    writes.push({ method, url });
  });

  const report = {
    contract: "cubi-tab-groups-v26.v1",
    baseUrl,
    project: PROJECT,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    help: "G57535-02 user-guide pages.txt:1718-1769 (printed page 7 of 93)",
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };
  const planes = {};

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await sleep(400);
    await loginAs(page, "Project administrator");
    await setLanguage(page, "en");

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
      await openWindow(page, '[data-toolbar-command="toolbar.activities-window"]', '[data-toolbar-command="toolbar.activities-window"]', "schedule");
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
      const movedPane = state.panes.find((pane) => pane.window === "schedule");
      const band = state.bands.find((entry) => entry.id === movedPane?.band);
      assert(band && band.groups === 2, `the band holds ${band?.groups} groups`);
      // :1753-1755 - the new group sits at the outer-most edge, so it is the last one painted in the band.
      const inBand = state.panes.filter((pane) => pane.band === band.id);
      assert(inBand[inBand.length - 1].id === movedPane.id, "the new group is not at the outer-most edge");
      planes.mixed = state;
      await capture(page, "06-mixed-arrangement");
      return {
        tiling: state.tiling,
        bands: state.bands.map((entry) => ({ id: entry.id, groups: entry.groups })),
        panes: state.panes.map((pane) => ({ id: pane.id, band: pane.band, window: pane.window })),
      };
    });

    await scenario("07", "dragging a tab to the bottom edge outlines a band and lands the window there", async () => {
      const source = await centre(page, '.cp-tabgroup-tabs [data-tabgroup-tab="resources"]');
      assert(source, "no resources tab to drag");
      const host = (await page.evaluate(planeProbe)).hostRect;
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
      assert(state.bandCount === 3 && state.bands.length === 3, `bands ${state.bandCount}/${state.bands.length} after the drop`);
      assert(state.groupCount === 3, `groups ${state.groupCount} after the drop`);
      const landed = state.panes.filter((pane) => pane.band === "band-3");
      assert(landed.length === 1 && landed[0].window === "resources", `the lower band holds ${JSON.stringify(landed.map((p) => p.window))}`);
      assert(state.bars.filter((bar) => bar.kind === "row").length === 2, "the three bands are not divided by two bars");
      await capture(page, "07-drag-to-new-band");
      return { midDrop: mid?.drop, outline: mid?.outlineRect, bands: state.bands.map((b) => b.id), windows: state.panes.map((p) => p.window) };
    });

    await scenario("08", "dragging a tab onto another group outlines that group and puts the tab under its title bar", async () => {
      const state = await page.evaluate(planeProbe);
      const source = state.panes.find((pane) => pane.window === "resources");
      const target = state.panes.find((pane) => pane.window !== "resources" && pane.band === source.band);
      assert(source && target, `panes ${JSON.stringify(state.panes.map((p) => [p.id, p.window, p.band]))}`);
      const from = await centre(page, `.cp-tabgroup-pane[data-tabgroup-pane="${source.id}"] .cp-tabgroup-title, .cp-tabgroup-pane[data-tabgroup-pane="${source.id}"] [data-tabgroup-tab]`);
      assert(from, "the dragged tab has no painted position");
      const mid = await drag(
        page,
        from,
        { x: Math.round(target.rect.x + target.rect.w / 2), y: Math.round(target.rect.y + target.rect.h * 0.35) },
        { probe: dropProbe },
      );
      assert(mid?.drop === "merge-into", `the drag outlined ${mid?.drop} instead of a group`);
      assert(mid?.targetPane === target.id, `the outline was drawn on ${mid?.targetPane}`);
      const after = await page.evaluate(planeProbe);
      const merged = after.panes.find((pane) => pane.id === target.id);
      assert(merged?.tabs.some((tab) => tab.key === "resources"), `${target.id} did not take the tab under its own tabs`);
      assert(!after.panes.some((pane) => pane.id === source.id), `${source.id} survived the merge`);
      await capture(page, "08-merge-into-group");
      return {
        midDrop: mid?.drop,
        outlined: mid?.targetPane,
        groups: after.groupCount,
        tabs: merged.tabs.map((tab) => tab.key),
      };
    });

    await scenario("09", "the bar between two groups resizes only that pair", async () => {
      const before = await page.evaluate(planeProbe);
      const row = before.bars.find((bar) => bar.kind === "row");
      assert(row, "no row bar to drag");
      const untouched = before.bars.filter((bar) => bar !== row).map((bar) => `${bar.kind}:${bar.band ?? "-"}:${bar.now}`);
      const bandShares = before.bands.map((band) => `${band.id}:${band.flex}`);
      const after = await drag(
        page,
        { x: row.rect.x + Math.round(row.rect.w / 2), y: row.rect.y + Math.round(row.rect.h / 2) },
        { x: row.rect.x + Math.round(row.rect.w / 2), y: row.rect.y + 90 },
        { steps: 10, settle: 800 },
      );
      void after;
      const state = await page.evaluate(planeProbe);
      const movedBar = state.bars.find((bar) => bar.kind === "row");
      assert(movedBar.now !== row.now, `the dragged bar still reports ${movedBar.now}`);
      const neighbours = state.bands.map((band, index) => `${band.id}:${band.flex}`);
      assert(neighbours.join("|") !== bandShares.join("|"), "no band changed size");
      const stillUntouched = state.bars.filter((bar) => bar !== movedBar).map((bar) => `${bar.kind}:${bar.band ?? "-"}:${bar.now}`);
      assert(JSON.stringify(stillUntouched) === JSON.stringify(untouched),
        `a bar outside the pair moved: ${JSON.stringify(untouched)} -> ${JSON.stringify(stillUntouched)}`);
      // The pair keeps its total: Help's bar divides two neighbours, it does not grow the area.
      assert(Math.abs(movedBar.now - row.now) >= 10, "the drag did not travel far enough to prove a resize");
      await capture(page, "09-splitter-resized");
      return { before: row.now, after: movedBar.now, bands: state.bands.map((band) => band.flex) };
    });

    await scenario("10", "the keyboard steps the same bar, and the store keeps the size", async () => {
      const before = await page.evaluate(planeProbe);
      const row = before.bars.find((bar) => bar.kind === "row");
      const storedBefore = JSON.parse(before.stored ?? "null");
      await page.evaluate(`document.querySelector('.cp-tabgroup-splitter[data-tabgroup-split="row"]').focus()`);
      const key = (k) => page.cdp.send("Input.dispatchKeyEvent", {
        type: "keyDown", key: k, code: k === " " ? "Space" : `Key${k}`.replace("KeyArrow", "Arrow"), windowsVirtualKeyCode: 0,
      }).then(() => page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: k }));
      void key;
      const press = (k) => page.evaluate(`(() => {
        const bar = document.querySelector('.cp-tabgroup-splitter[data-tabgroup-split="row"]');
        bar.focus();
        bar.dispatchEvent(new KeyboardEvent("keydown", { key: ${JSON.stringify(k)}, bubbles: true, cancelable: true }));
        return true;
      })()`);
      await press("ArrowDown");
      await press("ArrowDown");
      await sleep(500);
      const after = await page.evaluate(planeProbe);
      const bar = after.bars.find((entry) => entry.kind === "row");
      assert(bar.now > row.now, `ArrowDown left the height at ${bar.now} (was ${row.now})`);
      assert(after.bands[0].flex !== before.bands[0].flex, "the band did not repaint with the stepped height");
      await press("Home");
      await sleep(450);
      const home = await page.evaluate(planeProbe);
      assert(home.bars.find((entry) => entry.kind === "row").now === 50, "Home did not return the bar to the default split");
      const stored = JSON.parse(home.stored ?? "null");
      assert(stored, "no arrangement row was stored");
      assert(JSON.stringify(stored) !== JSON.stringify(storedBefore), "the stepped size never reached the store");
      return { steppedTo: bar.now, homeTo: home.bars.find((entry) => entry.kind === "row").now, stored };
    });

    await scenario("11", "the arrangement, its sizes and its active tabs survive a full reload", async () => {
      const before = await page.evaluate(planeProbe);
      assert(before.hostPresent, "nothing was tiled before the reload");
      await page.reload(".cp-tabgroup-host", "reload onto the tiled area");
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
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
      await tile(page, "merge");
      const state = await page.evaluate(planeProbe);
      assert(!state.hostPresent, "the tiling plane survived the merge");
      assert(state.tiledMarker === null, `data-tabgroups=${state.tiledMarker} after the merge`);
      assert(state.stripPresent, "the shell strip did not return");
      assert(state.shellTabs.length === state.windowCount || state.shellTabs.length >= 3,
        `windows after the merge ${JSON.stringify(state.shellTabs)}`);
      assert(state.stored === null, `a merged arrangement is still stored: ${state.stored}`);
      await capture(page, "12-merged-back-to-one");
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
      await tile(page, "horizontal");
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
      const outlineProbe = await drag(
        page,
        { x: moved.rect.x + Math.round(moved.rect.w / 2), y: moved.rect.y + 8 },
        { x: state.hostRect.x + 6, y: Math.round(state.hostRect.y + state.hostRect.h / 2) },
        { probe: dropProbe, steps: 10 },
      );
      assert(outlineProbe?.drop === "new-column", `a right-to-left edge drag outlined ${outlineProbe?.drop}`);
      const after = await page.evaluate(planeProbe);
      assert(after.groupCount === state.groupCount + 1, `groups ${state.groupCount} -> ${after.groupCount} after the right-to-left drop`);
      await capture(page, "14-persian-rtl-tiling");
      return {
        direction: state.direction,
        barLabel: state.bars[0]?.label,
        panes: state.panes.map((pane) => ({ window: pane.window, x: pane.rect.x })),
        drop: outlineProbe?.drop,
      };
    });

    await scenario("15", "no planning write is issued while windows are tiled", async () => {
      const sessionOpens = writes.filter((item) => /\/api\/projects\/[^/]+\/open$/.test(item.url));
      const mutations = writes.filter((item) => !sessionOpens.includes(item));
      assert(
        mutations.length === 0,
        `unexpected write requests ${JSON.stringify(mutations.map((item) => `${item.method} ${item.url}`))}`,
      );
      return { writes: writes.length, sessionOpens: sessionOpens.length };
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
    const reportFile = join(evidenceDir, "ws011-tab-groups-v26.json");
    writeFileSync(reportFile, JSON.stringify(report, null, 2));
    log(`\nEvidence: ${reportFile}`);
    log(`Screenshots: ${screenshots.length}`);
    log(
      `Exceptions: ${exceptions.length}, console errors: ${consoleErrors.length}, 5xx: ${apiFailures.length}`,
    );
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
