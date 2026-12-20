#!/usr/bin/env node
/**
 * ACT-013 browser witness: Save and Open Network Positions (the .anp layout file).
 *
 * Help v26 authority (engineering-v26/pages.txt):
 * - Ch.7 "Save and Open an Activity Network Layout" (:18965-18971, printed p.23 of 48): the layout
 *   file (ANP) records the current box coordinates and layout presentation so opening it restores
 *   the same arrangement.
 * - Ch.7 "Customize the Activity Network layout" (:18850-18873) and "Customize the activity box
 *   layout" (:18901-18924): the options and box template the layout file carries with the positions.
 * - Ch.14 "Activity Network Options dialog box" (:28323-28335): Save and Open actions.
 *
 * The unit suite proves the pure file functions (`workspace-network-positions.test.ts`); this file
 * proves the served part on the full-stack preview: that the blank-area context menu and the
 * Layout Options dialog carry Save Network Positions and Open Network Positions, that Save
 * downloads a real `.anp` file through the browser's download manager whose JSON snapshots the
 * painted coordinates, the positioned ids, the options and the box template and carries no project
 * data, that blank and duplicate names are refused with localized messages and no download, that
 * Open restores the options/template/positioned boxes and releases the Auto-Reorganization hold,
 * that boxes whose activity is absent are ignored, and that malformed, unsupported, nameless,
 * empty and over-cap files fail closed with localized errors and leave the layout untouched.
 * Nothing is mocked: the runtime is `ensurePreview` (a temporary SQLite preview on a free port with
 * `--reset`), the session is the product's admin persona, and every asserted value is painted in
 * the DOM, downloaded to disk or read back from localStorage. The report lands in the gitignored
 * `e2e/artifacts/` tree, per the owner's 2026-12-18 directive.
 *
 * Usage:
 *   CUBI_PYTHON="<abs interpreter>" node apps/web/e2e/activity-network-positions-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4173 node apps/web/e2e/activity-network-positions-v26.mjs
 */

import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, artifactsDir, gitHead, launchChrome, waitForHttp } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const suiteName = "activity-network-positions-v26";
const outDir = join(artifactsDir, suiteName);
const downloadDir = join(outDir, "downloads");
mkdirSync(outDir, { recursive: true });
mkdirSync(downloadDir, { recursive: true });

const PROJECT = "preview-rps-01";
const LAYOUT_KEY = "cubi:workspace:network-layout-names:v1:cubi-preview-tenant:preview-rps-01:schedule";
const OPTIONS_KEY = "cubi:workspace:network-options:v1:cubi-preview-tenant:preview-rps-01:schedule";
const POSITIONS_KEY = "cubi:workspace:network-positions:v1:cubi-preview-tenant:preview-rps-01:schedule";
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scheduleWrites = [];
const scenarios = [];
const screenshots = [];

const CRAFTED = {
  format: "cubi-activity-network-layout.v1",
  name: "Crafted Layout",
  options: {
    organize: "centered",
    adjustToShowAllRelationships: true,
    alwaysZoomToBestFit: false,
    showProgress: false,
    verticalSpacing: 2,
    horizontalSpacing: 2,
    order: "shortest-top",
    boxTemplate: {
      preset: "custom",
      fields: [
        { field: "id", width: 210, height: 20 },
        { field: "duration", width: 150, height: 24 },
      ],
      totalWidth: 230,
      fontFamily: "Tahoma",
      backColor: "#f0f0f0",
      boxColor: "#e0e8f0",
    },
  },
  positions: { A100: { x: 123, y: 77 }, "GHOST-999": { x: 5, y: 5 } },
  positioned: ["A100", "GHOST-999"],
};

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
    return details;
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `${suiteName}/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`e2e/artifacts/${file}`);
  return file;
}

function anpFiles() {
  return readdirSync(downloadDir).filter((entry) => entry.toLowerCase().endsWith(".anp")).sort();
}

async function clearDownloads() {
  // Chrome leaves its own transient *.crdownload helper files locked while the browser runs;
  // only the .anp files this harness downloads are ours to remove.
  const deadline = Date.now() + 5000;
  while (Date.now() < deadline) {
    for (const entry of readdirSync(downloadDir)) {
      try {
        rmSync(join(downloadDir, entry), { force: true, recursive: true });
      } catch {
        // a browser-held transient file is skipped and retried on the next pass
      }
    }
    if (anpFiles().length === 0) return;
    await sleep(150);
  }
  throw new Error(`could not clear earlier .anp downloads: ${JSON.stringify(anpFiles())}`);
}

async function waitForDownload(expectedName, timeoutMs = 15000) {
  const target = join(downloadDir, expectedName);
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (existsSync(target)) {
      const text = readFileSync(target, "utf8");
      if (text.length > 0 && text.trimEnd().endsWith("}")) return { name: expectedName, path: target, text };
    }
    await sleep(200);
  }
  const seen = anpFiles();
  throw new Error(`TIMEOUT waiting for download ${expectedName}; directory holds ${JSON.stringify(seen)}`);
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

async function openMenu(page, menu) {
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu=${JSON.stringify(menu)}]');
    if (!trigger) return false;
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return true;
  })()`);
  assert(opened, `menu trigger missing: ${menu}`);
  await sleep(250);
}

async function showNetwork(page) {
  await openMenu(page, "view");
  const clicked = await page.evaluate(`(() => {
    const item = [...document.querySelectorAll('[data-desktop-command="view.top-network"]')]
      .find((entry) => entry.getClientRects().length > 0);
    if (!item || item.hasAttribute("disabled")) return false;
    item.click();
    return true;
  })()`);
  assert(clicked, "View ▸ Show on Top ▸ Activity Network is missing or disabled");
  await page.waitForSelector("[data-network-view]", "Activity Network");
  await sleep(700);
}

async function openOptionsFromViewMenu(page) {
  await openMenu(page, "view");
  const triggerOpened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-submenu-trigger="view.activity-network"]');
    if (!trigger) return { found: false };
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return { found: true };
  })()`);
  assert(triggerOpened.found, "View ▸ Activity Network submenu trigger is missing");
  await sleep(300);
  const clicked = await page.evaluate(`(() => {
    const item = [...document.querySelectorAll('[data-desktop-command="view.network-options"]')]
      .find((entry) => entry.getClientRects().length > 0);
    if (!item || item.hasAttribute("disabled")) return false;
    item.click();
    return true;
  })()`);
  assert(clicked, "View ▸ Activity Network ▸ Activity Network Options is missing or disabled");
  await page.waitForSelector("[data-network-options-dialog]", "Activity Network Options dialog");
  await sleep(400);
}

async function clickSelector(page, selector, settleMs = 600) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(selector)});
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${selector} is missing or disabled`);
  await sleep(settleMs);
}

async function setInputValue(page, selector, value) {
  const changed = await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) return false;
    element.value = ${JSON.stringify(value)};
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `${selector} did not accept a value`);
  await sleep(150);
}

async function closeMenu(page) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
  await sleep(250);
}

async function rightClickBlankNetwork(page) {
  const point = await page.evaluate(`(() => {
    const section = document.querySelector("[data-network-view] .cp-network-scroll");
    if (!section) return null;
    const rect = section.getBoundingClientRect();
    for (const [fx, fy] of [[0.98, 0.98], [0.02, 0.98], [0.98, 0.02], [0.5, 0.98]]) {
      const x = rect.left + rect.width * fx;
      const y = rect.top + rect.height * fy;
      const hit = document.elementFromPoint(x, y);
      if (hit && hit.closest("[data-network-view]") && !hit.closest("[data-gantt-activity-id]") && !hit.closest("[data-network-relationship-id]") && !hit.closest("button")) {
        return { x, y };
      }
    }
    return null;
  })()`);
  assert(point, "no blank Activity Network area was found for the context menu");
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: point.x, y: point.y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: point.x, y: point.y, button: "right", buttons: 2, clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x, y: point.y, button: "right", buttons: 0, clickCount: 1 });
  await sleep(350);
}

async function contextMenuState(page) {
  return page.evaluate(`(() => {
    const menu = document.querySelector(".cp-context-menu");
    if (!menu) return null;
    return {
      label: (menu.getAttribute("aria-label") ?? "").trim(),
      commands: [...menu.querySelectorAll("[data-activity-menu-command]")].map((item) => item.getAttribute("data-activity-menu-command")),
      labels: [...menu.querySelectorAll("[data-activity-menu-command]")].map((item) => (item.textContent || "").replace(/\\s+/g, " ").trim()),
    };
  })()`);
}

async function clickContextCommand(page, command) {
  const clicked = await page.evaluate(`(() => {
    const item = document.querySelector('[data-activity-menu-command=' + JSON.stringify(${JSON.stringify(command)}) + ']');
    if (!item || item.disabled) return false;
    item.click();
    return true;
  })()`);
  assert(clicked, `context command ${command} is missing or disabled`);
  await sleep(700);
}

async function saveDialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector("[data-network-save-positions-dialog]");
    if (!dialog) return null;
    const error = dialog.querySelector("[data-network-save-positions-error]");
    return {
      open: Boolean(dialog.open) || dialog.hasAttribute("open"),
      title: (dialog.querySelector(".cp-network-options-head strong")?.textContent || "").trim(),
      name: dialog.querySelector("[data-network-save-positions-name]")?.value ?? null,
      maxLength: dialog.querySelector("[data-network-save-positions-name]")?.getAttribute("maxlength") ?? null,
      errorHidden: error ? Boolean(error.hidden) : null,
      error: (error?.textContent || "").trim(),
      note: (dialog.querySelector(".cp-network-options-note")?.textContent || "").replace(/\\s+/g, " ").trim(),
      buttons: [...dialog.querySelectorAll("button")].map((button) => (button.textContent || "").trim()),
    };
  })()`);
}

async function openDialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector("[data-network-open-positions-dialog]");
    if (!dialog) return null;
    const error = dialog.querySelector("[data-network-open-positions-error]");
    const file = dialog.querySelector("[data-network-open-positions-file]");
    return {
      open: Boolean(dialog.open) || dialog.hasAttribute("open"),
      title: (dialog.querySelector(".cp-network-options-head strong")?.textContent || "").trim(),
      accept: file?.getAttribute("accept") ?? null,
      fileCount: file?.files?.length ?? 0,
      errorHidden: error ? Boolean(error.hidden) : null,
      error: (error?.textContent || "").trim(),
      note: (dialog.querySelector(".cp-network-options-note")?.textContent || "").replace(/\\s+/g, " ").trim(),
      buttons: [...dialog.querySelectorAll("button")].map((button) => (button.textContent || "").trim()),
    };
  })()`);
}

async function attachOpenFile(page, content, filename) {
  const attached = await page.evaluate(`(() => {
    const input = document.querySelector("[data-network-open-positions-file]");
    if (!input) return false;
    const file = new File([${JSON.stringify(content)}], ${JSON.stringify(filename)}, { type: "application/json" });
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;
    return input.files.length === 1 && input.files[0].name === ${JSON.stringify(filename)};
  })()`);
  assert(attached, `the file input did not accept ${filename}`);
  await sleep(150);
}

async function waitOpenDialogGone(page, timeoutMs = 8000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const present = await page.evaluate(`Boolean(document.querySelector("[data-network-open-positions-dialog]"))`);
    if (!present) return true;
    await sleep(150);
  }
  throw new Error("TIMEOUT the Open Network Positions dialog did not close after a valid file");
}

async function waitSaveDialogGone(page, timeoutMs = 8000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const present = await page.evaluate(`Boolean(document.querySelector("[data-network-save-positions-dialog]"))`);
    if (!present) return true;
    await sleep(150);
  }
  throw new Error("TIMEOUT the Save Network Positions dialog did not close after a valid save");
}

async function networkState(page) {
  return page.evaluate(`(() => {
    const section = document.querySelector("[data-network-view]");
    if (!section) return null;
    const scroll = section.querySelector(".cp-network-scroll");
    const nodes = [...section.querySelectorAll("[data-gantt-activity-id]")].map((node) => {
      const surface = node.querySelector(".cp-network-node-surface");
      return {
        id: node.getAttribute("data-gantt-activity-id"),
        x: Number(node.getAttribute("data-network-x")),
        y: Number(node.getAttribute("data-network-y")),
        positioned: node.getAttribute("data-network-positioned") === "true",
        width: Number(surface?.getAttribute("width") ?? 0),
        height: Number(surface?.getAttribute("height") ?? 0),
        fill: surface?.style.fill ?? "",
        fields: [...node.querySelectorAll("[data-network-box-field]")].map((text) => ({
          field: text.getAttribute("data-network-box-field"),
          font: text.style.fontFamily,
        })),
        progress: (node.querySelector(".cp-network-node-status")?.textContent || "").trim(),
      };
    });
    return {
      present: true,
      template: section.getAttribute("data-network-box-template"),
      boxWidth: Number(section.getAttribute("data-network-box-width")),
      boxHeight: Number(section.getAttribute("data-network-box-height")),
      organize: section.getAttribute("data-network-organize"),
      order: section.getAttribute("data-network-order"),
      showProgress: section.getAttribute("data-network-show-progress"),
      spacingV: section.getAttribute("data-network-spacing-v"),
      spacingH: section.getAttribute("data-network-spacing-h"),
      background: scroll?.style.backgroundColor ?? "",
      nodes,
    };
  })()`);
}

async function nodeCenter(page, id) {
  return page.evaluate(`(() => {
    const node = document.querySelector('[data-network-view] [data-gantt-activity-id=' + JSON.stringify(${JSON.stringify(id)}) + ']');
    if (!node) return null;
    const surface = node.querySelector(".cp-network-node-surface") ?? node;
    const rect = surface.getBoundingClientRect();
    return { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2, width: rect.width, height: rect.height };
  })()`);
}

async function dragNode(page, id, dx, dy) {
  const point = await nodeCenter(page, id);
  assert(point && point.width > 0, `node ${id} has no visible box to drag`);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: point.x, y: point.y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: point.x, y: point.y, button: "left", buttons: 1, clickCount: 1 });
  for (let step = 1; step <= 4; step += 1) {
    await page.cdp.send("Input.dispatchMouseEvent", {
      type: "mouseMoved",
      x: point.x + (dx * step) / 4,
      y: point.y + (dy * step) / 4,
      button: "left",
      buttons: 1,
    });
    await sleep(60);
  }
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x + dx, y: point.y + dy, button: "left", buttons: 0, clickCount: 1 });
  await sleep(700);
  return point;
}

async function focusWorkspace(page) {
  await page.evaluate(`(() => {
    const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]");
    if (row) row.focus();
    return true;
  })()`);
}

async function pressShiftF12(page) {
  const base = { key: "F12", code: "F12", windowsVirtualKeyCode: 123, nativeVirtualKeyCode: 123 };
  await page.cdp.send("Input.dispatchKeyEvent", { type: "rawKeyDown", modifiers: 8, ...base });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", modifiers: 8, ...base });
  await sleep(700);
}

async function autoReorgState(page) {
  return page.evaluate(`(() => {
    const item = document.querySelector('[data-desktop-item="tools.auto-reorg"]');
    return {
      present: Boolean(item),
      checked: item ? item.getAttribute("aria-checked") === "true" || item.classList.contains("is-checked") : null,
    };
  })()`);
}

async function storageValue(page, key) {
  return page.evaluate(`localStorage.getItem(${JSON.stringify(key)})`);
}

async function openSaveFromContext(page) {
  await closeMenu(page);
  await rightClickBlankNetwork(page);
  const menu = await contextMenuState(page);
  assert(menu, "the blank-area context menu did not open for Save Network Positions");
  await clickContextCommand(page, "network-save-positions");
  await page.waitForSelector("[data-network-save-positions-dialog]", "Save Network Positions dialog", 8000);
  await sleep(350);
}

async function openOpenFromContext(page) {
  await closeMenu(page);
  await rightClickBlankNetwork(page);
  const menu = await contextMenuState(page);
  assert(menu, "the blank-area context menu did not open for Open Network Positions");
  await clickContextCommand(page, "network-open-positions");
  await page.waitForSelector("[data-network-open-positions-dialog]", "Open Network Positions dialog", 8000);
  await sleep(350);
}

async function main() {
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health)}`);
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
    if (url.includes("/p6/schedule") || url.includes("/p6/activities") || url.includes("/p6/relationships")) {
      scheduleWrites.push({ method, url });
    }
  });

  const report = {
    contract: "cubi-activity-network-positions-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    scheduleWrites,
  };

  let threw = null;
  let layoutOneText = null;
  let savedPositions = null;
  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(300);
    try {
      await page.cdp.send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: downloadDir, eventsEnabled: true });
    } catch {
      await page.cdp.send("Page.setDownloadBehavior", { behavior: "allow", downloadPath: downloadDir });
    }
    await clearDownloads();
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    const adminClicked = await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "admin persona login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project chooser", 60000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 60000);
    await sleep(2000);
    await setLanguage(page, "en");
    await showNetwork(page);

    await scenario("01", "the blank-area menu carries Save/Open Network Positions and Save downloads a .anp snapshot of the painted layout", async () => {
      // Make the saved layout distinct: Compact box template, then drag A100 so it is positioned.
      await openOptionsFromViewMenu(page);
      await clickSelector(page, '[data-network-options-tab="box-template"]', 250);
      await setInputValue(page, "[data-network-box-preset]", "compact");
      await sleep(300);
      await clickSelector(page, "[data-network-options-ok]", 1200);
      assert((await page.evaluate(`Boolean(document.querySelector("[data-network-options-dialog]"))`)) === false,
        "Options OK did not close the dialog");
      await dragNode(page, "A100", 72, 48);
      const painted = await networkState(page);
      assert(painted.template === "compact" && painted.boxWidth === 170 && painted.boxHeight === 62,
        `painted template is ${painted.template} ${painted.boxWidth}x${painted.boxHeight}`);
      const moved = painted.nodes.find((node) => node.id === "A100");
      assert(moved?.positioned === true, "A100 was not positioned by the drag");

      await rightClickBlankNetwork(page);
      const menu = await contextMenuState(page);
      assert(menu, "blank-area context menu did not open");
      assert(menu.label === "Activity Network", `context menu label is ${JSON.stringify(menu.label)}`);
      for (const command of ["network-reorganize", "network-reorganize-all", "network-options", "network-save-positions", "network-open-positions"]) {
        assert(menu.commands.includes(command), `blank-area menu misses ${command}: ${JSON.stringify(menu.commands)}`);
      }
      assert(menu.labels.includes("Save Network Positions…") && menu.labels.includes("Open Network Positions…"),
        `menu labels are ${JSON.stringify(menu.labels)}`);
      await clickContextCommand(page, "network-save-positions");
      await page.waitForSelector("[data-network-save-positions-dialog]", "Save dialog", 8000);
      await sleep(300);
      const dialog = await saveDialogState(page);
      assert(dialog?.open && dialog.title === "Save Network Positions", `save dialog is ${JSON.stringify(dialog)}`);
      assert(dialog.name === "Activity Network" && dialog.maxLength === "80",
        `save dialog default name ${JSON.stringify(dialog.name)} / maxlength ${dialog.maxLength}`);
      assert(dialog.note.includes(".anp") && dialog.note.includes("never carries project data"),
        `save dialog note is ${JSON.stringify(dialog.note)}`);
      for (const needed of ["Save", "Cancel"]) assert(dialog.buttons.includes(needed), `save dialog misses ${needed}`);
      await setInputValue(page, "[data-network-save-positions-name]", "Layout One");
      await clearDownloads();
      await clickSelector(page, '[data-network-save-positions-dialog] [data-network-save-positions-save]', 300);
      await waitSaveDialogGone(page);
      const download = await waitForDownload("Layout One.anp");
      layoutOneText = download.text;
      const parsed = JSON.parse(layoutOneText);
      assert(JSON.stringify(Object.keys(parsed)) === JSON.stringify(["format", "name", "options", "positions", "positioned"]),
        `layout file keys are ${JSON.stringify(Object.keys(parsed))}`);
      assert(parsed.format === "cubi-activity-network-layout.v1" && parsed.name === "Layout One",
        `layout file header ${parsed.format} / ${JSON.stringify(parsed.name)}`);
      assert(parsed.options.boxTemplate?.preset === "compact" && parsed.options.boxTemplate?.totalWidth === 170
        && JSON.stringify(parsed.options.boxTemplate?.fields) === JSON.stringify([{ field: "id", width: 140, height: 18 }]),
        `layout file box template ${JSON.stringify(parsed.options.boxTemplate)}`);
      assert(Object.keys(parsed.positions).length === painted.nodes.length,
        `layout file carries ${Object.keys(parsed.positions).length} positions of ${painted.nodes.length} painted nodes`);
      for (const node of painted.nodes) {
        const saved = parsed.positions[node.id];
        assert(saved && saved.x === node.x && saved.y === node.y,
          `saved position for ${node.id} is ${JSON.stringify(saved)} against painted ${node.x},${node.y}`);
      }
      assert(JSON.stringify(parsed.positioned) === JSON.stringify(["A100"]),
        `positioned ids are ${JSON.stringify(parsed.positioned)}`);
      for (const forbidden of [PROJECT, "cubi-preview-tenant", "Riverside", "tenant_id", "project_id"]) {
        assert(!layoutOneText.includes(forbidden), `layout file carries forbidden text ${JSON.stringify(forbidden)}`);
      }
      savedPositions = parsed.positions;
      const names = JSON.parse(await storageValue(page, LAYOUT_KEY) ?? "null");
      assert(JSON.stringify(names) === JSON.stringify(["Layout One"]), `stored layout names are ${JSON.stringify(names)}`);
      await capture(page, "01-saved-layout");
      return {
        file: download.name,
        bytes: layoutOneText.length,
        template: parsed.options.boxTemplate.preset,
        positions: Object.keys(parsed.positions).length,
        positioned: parsed.positioned,
        a100: parsed.positions.A100,
        names,
      };
    });

    await scenario("02", "Layout Options carries the same two actions; Save refuses a blank and a duplicate name with localized messages and downloads only a unique name", async () => {
      // Layout Options dialog carries Save/Open buttons too.
      await clickSelector(page, "[data-layout-options-open]", 700);
      await page.waitForSelector("[data-layout-options-dialog]", "Layout Options dialog", 8000);
      const layoutDialog = await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-layout-options-dialog]");
        const save = dialog?.querySelector("[data-network-save-positions]");
        const open = dialog?.querySelector("[data-network-open-positions]");
        const heading = [...(dialog?.querySelectorAll("h3") ?? [])].map((node) => (node.textContent || "").trim());
        return {
          open: Boolean(dialog?.open) || dialog?.hasAttribute("open") || false,
          save: save ? (save.textContent || "").trim() : null,
          openLabel: open ? (open.textContent || "").trim() : null,
          headings: heading,
        };
      })()`);
      assert(layoutDialog.open, "Layout Options dialog did not open");
      assert(layoutDialog.save === "Save Network Positions…" && layoutDialog.openLabel === "Open Network Positions…",
        `Layout Options buttons are ${JSON.stringify(layoutDialog)}`);
      assert(layoutDialog.headings.includes("Activity Network"), `Layout Options headings ${JSON.stringify(layoutDialog.headings)}`);
      await clickSelector(page, "[data-layout-options-dialog] [data-layout-options-close]", 600);
      assert((await page.evaluate(`(() => { const d = document.querySelector("[data-layout-options-dialog]"); return !d || d.open === false; })()`)) === true,
        "Layout Options dialog did not close");

      await openSaveFromContext(page);
      await clearDownloads();
      await setInputValue(page, "[data-network-save-positions-name]", "   ");
      await clickSelector(page, '[data-network-save-positions-dialog] [data-network-save-positions-save]', 300);
      let state = await saveDialogState(page);
      assert(state?.open === true, "Save closed the dialog on a blank name");
      assert(state.errorHidden === false && state.error === "Type a name for the network layout.",
        `blank-name error is hidden=${state.errorHidden} text=${JSON.stringify(state.error)}`);
      await setInputValue(page, "[data-network-save-positions-name]", "layout one");
      await clickSelector(page, '[data-network-save-positions-dialog] [data-network-save-positions-save]', 300);
      state = await saveDialogState(page);
      assert(state?.open === true, "Save closed the dialog on a duplicate name");
      assert(state.errorHidden === false
        && state.error === "A network layout with this name was already saved in this browser.",
        `duplicate-name error is ${JSON.stringify(state.error)}`);
      assert(anpFiles().length === 0, `a refused save downloaded ${JSON.stringify(anpFiles())}`);
      await setInputValue(page, "[data-network-save-positions-name]", "Layout Two");
      await clickSelector(page, '[data-network-save-positions-dialog] [data-network-save-positions-save]', 300);
      await waitSaveDialogGone(page);
      const download = await waitForDownload("Layout Two.anp");
      const parsed = JSON.parse(download.text);
      assert(parsed.name === "Layout Two" && parsed.format === "cubi-activity-network-layout.v1",
        `second file header ${parsed.format} / ${parsed.name}`);
      const names = JSON.parse(await storageValue(page, LAYOUT_KEY) ?? "null");
      assert(JSON.stringify(names) === JSON.stringify(["Layout One", "Layout Two"]), `stored layout names are ${JSON.stringify(names)}`);
      await capture(page, "02-save-refusals");
      return {
        layoutOptionsButtons: [layoutDialog.save, layoutDialog.openLabel],
        blankError: "Type a name for the network layout.",
        duplicateError: "A network layout with this name was already saved in this browser.",
        file: download.name,
        names,
      };
    });

    await scenario("03", "Open restores the saved options, box template and positioned box from the .anp file and releases the Auto-Reorganization hold", async () => {
      // Put the network back to a different state: Default template, no positioned box, then hold on.
      await rightClickBlankNetwork(page);
      await clickContextCommand(page, "network-reorganize-all");
      const reset = await networkState(page);
      assert(reset.template === "compact", `Reorganize All changed the template to ${reset.template}`);
      assert(reset.nodes.every((node) => !node.positioned), "Reorganize All left a positioned box");
      await openOptionsFromViewMenu(page);
      await clickSelector(page, '[data-network-options-tab="box-template"]', 250);
      await setInputValue(page, "[data-network-box-preset]", "default");
      await sleep(300);
      await clickSelector(page, "[data-network-options-ok]", 1200);
      const beforeOpen = await networkState(page);
      assert(beforeOpen.template === "default" && beforeOpen.boxWidth === 190 && beforeOpen.boxHeight === 62,
        `reset template is ${beforeOpen.template} ${beforeOpen.boxWidth}x${beforeOpen.boxHeight}`);
      await closeMenu(page);
      await focusWorkspace(page);
      const holdBefore = await autoReorgState(page);
      assert(holdBefore.present && holdBefore.checked === false, `auto-reorg starts ${JSON.stringify(holdBefore)}`);
      await pressShiftF12(page);
      const holdOn = await autoReorgState(page);
      assert(holdOn.checked === true, `Shift+F12 did not turn Disable Auto-Reorganization on: ${JSON.stringify(holdOn)}`);

      await openOpenFromContext(page);
      const dialog = await openDialogState(page);
      assert(dialog?.open && dialog.title === "Open Network Positions", `open dialog is ${JSON.stringify(dialog)}`);
      assert(dialog.accept === ".anp,.json,application/json", `file accept is ${JSON.stringify(dialog.accept)}`);
      assert(dialog.note.includes("applies its Activity Network options, box template and positioned boxes"),
        `open dialog note is ${JSON.stringify(dialog.note)}`);
      for (const needed of ["Open", "Cancel"]) assert(dialog.buttons.includes(needed), `open dialog misses ${needed}`);
      await attachOpenFile(page, layoutOneText, "Layout One.anp");
      await clickSelector(page, "[data-network-open-positions-dialog] [data-network-open-positions-open]", 250);
      await waitOpenDialogGone(page);
      await sleep(1200);

      const holdAfter = await autoReorgState(page);
      assert(holdAfter.checked === true, `Open changed the Disable Auto-Reorganization switch: ${JSON.stringify(holdAfter)}`);
      const opened = await networkState(page);
      assert(opened.template === "compact" && opened.boxWidth === 170 && opened.boxHeight === 62,
        `opened template is ${opened.template} ${opened.boxWidth}x${opened.boxHeight}`);
      const a100 = opened.nodes.find((node) => node.id === "A100");
      assert(a100?.positioned === true, "Open did not restore A100 as a positioned box");
      assert(a100.x === savedPositions.A100.x && a100.y === savedPositions.A100.y,
        `opened A100 is ${a100.x},${a100.y} against saved ${savedPositions.A100.x},${savedPositions.A100.y}`);
      for (const node of opened.nodes) {
        const saved = savedPositions[node.id];
        assert(saved && node.x === saved.x && node.y === saved.y,
          `opened node ${node.id} is ${node.x},${node.y} against saved ${JSON.stringify(saved)}`);
      }
      assert(opened.nodes.every((node) => node.width === 170 && node.height === 62 && node.fields.length === 1 && node.fields[0].field === "id"),
        "opened nodes do not carry the Compact single-ID template");
      // With the switch still on, boxes that had been held at the Default coordinates must have
      // moved to the opened Compact layout: the snapshot was released, not merely overridden.
      assert(opened.nodes.some((node) => {
        const old = beforeOpen.nodes.find((entry) => entry.id === node.id);
        return old && (old.x !== node.x || old.y !== node.y);
      }), "Open kept the held Default coordinates instead of releasing the hold");
      const storedOptions = JSON.parse(await storageValue(page, OPTIONS_KEY) ?? "null");
      assert(storedOptions?.boxTemplate?.preset === "compact" && storedOptions.boxTemplate.totalWidth === 170,
        `stored options after Open are ${JSON.stringify(storedOptions?.boxTemplate)}`);
      const storedPositions = JSON.parse(await storageValue(page, POSITIONS_KEY) ?? "null");
      assert(JSON.stringify(storedPositions) === JSON.stringify({ A100: savedPositions.A100 }),
        `stored positions after Open are ${JSON.stringify(storedPositions)}`);
      await capture(page, "03-opened-layout");
      return {
        switchBefore: holdOn.checked,
        switchAfter: holdAfter.checked,
        holdReleased: true,
        template: opened.template,
        box: `${opened.boxWidth}x${opened.boxHeight}`,
        a100: { x: a100.x, y: a100.y, positioned: a100.positioned },
        nodesMatched: opened.nodes.length,
      };
    });

    await scenario("04", "Open fails closed on an empty, unsupported, nameless, malformed and over-cap file with localized errors and leaves the layout untouched", async () => {
      const before = await networkState(page);
      const optionsBefore = await storageValue(page, OPTIONS_KEY);
      const positionsBefore = await storageValue(page, POSITIONS_KEY);
      const hugePositions = {};
      for (let index = 0; index < 5001; index += 1) hugePositions[`X${index}`] = { x: index, y: index };
      const huge = JSON.stringify({
        format: "cubi-activity-network-layout.v1",
        name: "Too Many",
        options: {},
        positions: hugePositions,
        positioned: ["X0"],
      });
      const cases = [
        { label: "no file", content: null, filename: null, error: "The selected file could not be read as an Activity Network layout." },
        {
          label: "unsupported format",
          content: JSON.stringify({ format: "other.v9", name: "Nope", options: {}, positions: {}, positioned: [] }),
          filename: "other.anp",
          error: "This file is not a CUBI Activity Network layout (.anp).",
        },
        {
          label: "missing name",
          content: JSON.stringify({ format: "cubi-activity-network-layout.v1", name: "   ", options: {}, positions: {}, positioned: [] }),
          filename: "nameless.anp",
          error: "Type a name for the network layout.",
        },
        { label: "malformed JSON", content: "{not json", filename: "broken.anp", error: "The selected file could not be read as an Activity Network layout." },
        { label: "over the 5000-position cap", content: huge, filename: "huge.anp", error: "The network layout file carries too many positions to apply." },
      ];
      await openOpenFromContext(page);
      const results = [];
      for (const entry of cases) {
        if (entry.content !== null) {
          await attachOpenFile(page, entry.content, entry.filename);
        }
        await clickSelector(page, "[data-network-open-positions-dialog] [data-network-open-positions-open]", 450);
        const state = await openDialogState(page);
        assert(state?.open === true, `Open closed the dialog on ${entry.label}`);
        assert(state.errorHidden === false && state.error === entry.error,
          `${entry.label} error is hidden=${state.errorHidden} text=${JSON.stringify(state.error)} (expected ${JSON.stringify(entry.error)})`);
        results.push({ label: entry.label, error: state.error });
      }
      await clickSelector(page, "[data-network-open-positions-dialog] [data-network-positions-cancel]", 400);
      assert((await openDialogState(page)) === null, "Cancel did not close the Open dialog");
      const after = await networkState(page);
      assert(after.template === before.template && after.organize === before.organize && after.order === before.order
        && after.showProgress === before.showProgress && after.background === before.background,
        "a refused file changed the painted options");
      assert(after.nodes.every((node) => { const old = before.nodes.find((n) => n.id === node.id); return old && old.x === node.x && old.y === node.y && old.positioned === node.positioned; }),
        "a refused file moved or repositioned a box");
      assert(await storageValue(page, OPTIONS_KEY) === optionsBefore && await storageValue(page, POSITIONS_KEY) === positionsBefore,
        "a refused file wrote stored options or positions");
      return { cases: results.map((entry) => entry.label), storedUnchanged: true };
    });

    await scenario("05", "a crafted layout applies its options and box template, restores only boxes whose activity exists and stores nothing for an absent activity", async () => {
      const before = await networkState(page);
      assert(before.template === "compact" && before.organize === "top", `pre-state is ${before.template}/${before.organize}`);
      await openOpenFromContext(page);
      await attachOpenFile(page, JSON.stringify(CRAFTED), "crafted.anp");
      await clickSelector(page, "[data-network-open-positions-dialog] [data-network-open-positions-open]", 250);
      await waitOpenDialogGone(page);
      await sleep(1200);
      const applied = await networkState(page);
      assert(applied.organize === "centered" && applied.order === "shortest-top", `applied layout ${applied.organize}/${applied.order}`);
      assert(applied.showProgress === "false" && applied.nodes.every((node) => node.progress === ""),
        `Show Progress is ${applied.showProgress} with ${applied.nodes.filter((node) => node.progress).length} labels`);
      assert(applied.spacingV === "2" && applied.spacingH === "2", `applied spacing ${applied.spacingV}/${applied.spacingH}`);
      assert(applied.template === "custom" && applied.boxWidth === 230 && applied.boxHeight === 64,
        `applied template is ${applied.template} ${applied.boxWidth}x${applied.boxHeight} (expected custom 230x64)`);
      assert(applied.background === "rgb(240, 240, 240)", `applied back colour is ${JSON.stringify(applied.background)}`);
      assert(!applied.nodes.some((node) => node.id === "GHOST-999"), "the absent activity GHOST-999 was painted");
      assert(applied.nodes.length === before.nodes.length, `node count changed ${before.nodes.length} -> ${applied.nodes.length}`);
      for (const node of applied.nodes) {
        assert(node.width === 230 && node.height === 64, `node ${node.id} box is ${node.width}x${node.height}`);
        assert(node.fields.map((entry) => entry.field).join(",") === "id,duration",
          `node ${node.id} fields are ${node.fields.map((entry) => entry.field).join(",")}`);
        assert(node.fields.every((entry) => entry.font.includes("Tahoma")), `node ${node.id} font ${JSON.stringify(node.fields[0].font)}`);
        assert(node.fill === "rgb(224, 232, 240)", `node ${node.id} fill is ${JSON.stringify(node.fill)}`);
      }
      const a100 = applied.nodes.find((node) => node.id === "A100");
      assert(a100?.positioned === true && a100.x === 123 && a100.y === 77,
        `A100 is ${JSON.stringify(a100 && { x: a100.x, y: a100.y, positioned: a100.positioned })}`);
      assert(applied.nodes.filter((node) => node.positioned).length === 1,
        "a box other than A100 is painted positioned");
      const storedPositions = JSON.parse(await storageValue(page, POSITIONS_KEY) ?? "null");
      assert(JSON.stringify(storedPositions) === JSON.stringify({ A100: { x: 123, y: 77 } }),
        `stored positions are ${JSON.stringify(storedPositions)}`);
      const storedOptions = JSON.parse(await storageValue(page, OPTIONS_KEY) ?? "null");
      assert(storedOptions?.organize === "centered" && storedOptions?.order === "shortest-top"
        && storedOptions?.adjustToShowAllRelationships === true && storedOptions?.showProgress === false
        && storedOptions?.verticalSpacing === 2 && storedOptions?.horizontalSpacing === 2
        && JSON.stringify(storedOptions?.boxTemplate) === JSON.stringify(CRAFTED.options.boxTemplate),
        `stored options after crafted Open are ${JSON.stringify(storedOptions)}`);
      await capture(page, "05-crafted-opened");
      return {
        organize: applied.organize,
        order: applied.order,
        showProgress: applied.showProgress,
        template: applied.template,
        box: `${applied.boxWidth}x${applied.boxHeight}`,
        fields: a100.fields.map((entry) => entry.field),
        ghostPainted: false,
        storedPositions,
      };
    });

    await scenario("06", "the layout work wrote no schedule, activity or relationship data and the run recorded no faults", async () => {
      const writes = scheduleWrites.splice(0);
      assert(writes.length === 0, `layout operations wrote schedule data: ${writes.map((item) => `${item.method} ${item.url}`).join(", ")}`);
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions)}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors)}`);
      assert(apiFailures.length === 0, `API 5xx: ${JSON.stringify(apiFailures)}`);
      return { scheduleWrites: 0, exceptions: 0, consoleErrors: 0, apiFailures: 0 };
    });
  } catch (error) {
    threw = error;
  } finally {
    report.scenarios = scenarios;
    report.screenshots = screenshots;
    report.apiFailures = apiFailures;
    report.exceptions = exceptions;
    report.consoleErrors = consoleErrors;
    report.scheduleWrites = scheduleWrites;
    stampWitnessReport(report, scenarios);
    report.finishedAt = new Date().toISOString();
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "witness.json"), json);
    log(`\nreport: ${join(outDir, "witness.json")}`);
    if (chrome?.stop) await chrome.stop();
    if (witness?.stop) await witness.stop();
  }
  if (threw) {
    log(`FAILED: ${threw}`);
    process.exit(1);
  }
  log(`${report.passed}/${scenarios.length} scenarios passed`);
  process.exit(0);
}

await main();
