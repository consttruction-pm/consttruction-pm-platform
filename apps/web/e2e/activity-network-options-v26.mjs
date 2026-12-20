#!/usr/bin/env node
/**
 * ACT-013 browser witness: Activity Network layout options, Reorganize and the hold.
 *
 * Help v26 authority (engineering-v26/pages.txt):
 * - Ch.7 "Customize the Activity Network layout" (:18850-18873, printed p.22 of 48): the dialog
 *   opens from View ▸ Activity Network ▸ Activity Network Options and carries Organization Options
 *   (Organize Along the Top / Organize Centered), Adjust to Show All Relationships, Always Zoom to
 *   Best Fit After Reorganize, Show Progress, vertical and horizontal spacing factors and the
 *   Network Order Options (Longest on Top / Shortest on Top); "To preview your changes, click Apply."
 * - Ch.7 "Reorganize the Activity Network layout" (:18883-18895): Reorganize moves every box except
 *   the operator-positioned ones, Reorganize All moves every box.
 * - Ch.11 "Reorganizing window data automatically" (:24285-24303) and "Enable or disable
 *   auto-reorganization" (:24317-24339): while Disable Auto-Reorganization is on for the active
 *   window, a data change holds the window's arrangement still until a view change, filter, cut,
 *   copy, paste or refresh reorganizes it.
 *
 * The unit suites prove the pure functions (`workspace-network-layout.test.ts`); this file proves
 * the part only the served app can prove: that the View menu row and the header Options button
 * open the dialog, that Apply/OK/Cancel persist or discard the options and repaint the layout
 * attributes and box coordinates, that a drag positions a box and Reorganize keeps it while
 * Reorganize All clears it, and that the Auto-Reorganization hold keeps the snaphotted box
 * coordinates until Reorganize releases them. Nothing is mocked: the runtime is
 * `ensurePreview` (a temporary SQLite preview on a free port with `--reset`), the session is the
 * product's own persona login, and every value asserted here is painted in the DOM. The report
 * lands in the gitignored `e2e/artifacts/` tree, as the owner's 2026-12-18 directive asks.
 *
 * Usage:
 *   CUBI_PYTHON="<abs interpreter>" node apps/web/e2e/activity-network-options-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4173 node apps/web/e2e/activity-network-options-v26.mjs
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, artifactsDir, gitHead, launchChrome, waitForHttp } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const suiteName = "activity-network-options-v26";
const outDir = join(artifactsDir, suiteName);
mkdirSync(outDir, { recursive: true });

const PROJECT = "preview-rps-01";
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
    return { found: true, label: (trigger.textContent || "").replace(/\\s+/g, " ").trim() };
  })()`);
  assert(triggerOpened.found, "View ▸ Activity Network submenu trigger is missing");
  await sleep(300);
  // The submenu paints asynchronously after a reload on a loaded host: poll until the visible
  // row exists instead of sampling once, so a slow paint is waited for rather than reported red.
  let clicked = false;
  const deadline = Date.now() + 5000;
  while (Date.now() < deadline && !clicked) {
    clicked = await page.evaluate(`(() => {
      const trigger = document.querySelector('[data-desktop-submenu-trigger="view.activity-network"]');
      if (trigger && trigger.getAttribute("aria-expanded") !== "true") trigger.click();
      const item = [...document.querySelectorAll('[data-desktop-command="view.network-options"]')]
        .find((entry) => entry.getClientRects().length > 0);
      if (!item || item.hasAttribute("disabled")) return false;
      item.click();
      return true;
    })()`);
    if (!clicked) await sleep(200);
  }
  assert(clicked, "View ▸ Activity Network ▸ Activity Network Options is missing or disabled");
  await page.waitForSelector("[data-network-options-dialog]", "Activity Network Options dialog");
  await sleep(400);
  return triggerOpened.label;
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector("[data-network-options-dialog]");
    if (!dialog) return null;
    const radio = (name) => {
      const checked = dialog.querySelector('[data-network-option="' + name + '"]:checked');
      return checked ? checked.value : null;
    };
    const field = (name) => dialog.querySelector('[data-network-option="' + name + '"]');
    return {
      open: Boolean(dialog.open) || dialog.hasAttribute("open"),
      title: (dialog.querySelector(".cp-network-options-head strong")?.textContent || "").trim(),
      organize: radio("organize"),
      order: radio("order"),
      adjust: Boolean(field("adjustToShowAllRelationships")?.checked),
      alwaysZoom: Boolean(field("alwaysZoomToBestFit")?.checked),
      showProgress: Boolean(field("showProgress")?.checked),
      vertical: field("verticalSpacing")?.value ?? null,
      horizontal: field("horizontalSpacing")?.value ?? null,
      buttons: [...dialog.querySelectorAll("button")].map((b) => (b.textContent || "").trim()),
    };
  })()`);
}

async function setDialogField(page, name, value) {
  const changed = await page.evaluate(`(() => {
    const dialog = document.querySelector("[data-network-options-dialog]");
    if (!dialog) return false;
    const fields = [...dialog.querySelectorAll('[data-network-option=' + JSON.stringify(${JSON.stringify(name)}) + ']')];
    if (!fields.length) return false;
    const value = ${JSON.stringify(value)};
    if (fields[0].type === "radio") {
      const match = fields.find((field) => field.value === value);
      if (!match) return false;
      match.checked = true;
      match.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    }
    if (fields[0].type === "checkbox") {
      if (fields[0].checked !== Boolean(value)) fields[0].click();
      return fields[0].checked === Boolean(value);
    }
    fields[0].value = String(value);
    fields[0].dispatchEvent(new Event("input", { bubbles: true }));
    return fields[0].value === String(value);
  })()`);
  assert(changed, `dialog field ${name} did not accept ${JSON.stringify(value)}`);
  await sleep(150);
}

async function clickDialogButton(page, selector) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(selector)});
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${selector} is missing or disabled`);
  await sleep(1200);
}

async function networkState(page) {
  return page.evaluate(`(() => {
    const section = document.querySelector("[data-network-view]");
    if (!section) return null;
    const nodes = [...section.querySelectorAll("[data-gantt-activity-id]")].map((node) => ({
      id: node.getAttribute("data-gantt-activity-id"),
      x: Number(node.getAttribute("data-network-x")),
      y: Number(node.getAttribute("data-network-y")),
      positioned: node.getAttribute("data-network-positioned") === "true",
      progressText: (node.querySelector(".cp-network-node-status")?.textContent || "").trim(),
    }));
    return {
      present: true,
      organize: section.getAttribute("data-network-organize"),
      order: section.getAttribute("data-network-order"),
      showProgress: section.getAttribute("data-network-show-progress"),
      spacingV: section.getAttribute("data-network-spacing-v"),
      spacingH: section.getAttribute("data-network-spacing-h"),
      baseWidth: Number(section.getAttribute("data-network-base-width")),
      baseHeight: Number(section.getAttribute("data-network-base-height")),
      zoom: Number(section.getAttribute("data-network-zoom")),
      nodeCount: nodes.length,
      progressLabels: nodes.filter((node) => node.progressText.length > 0).length,
      nodes,
      optionsButton: Boolean(section.querySelector("[data-network-options-open]")),
    };
  })()`);
}

function nodeOf(state, id) {
  const node = state?.nodes.find((entry) => entry.id === id);
  assert(node, `node ${id} is not painted; painted: ${(state?.nodes ?? []).map((entry) => entry.id).join(",")}`);
  return node;
}

function samePositions(a, b) {
  return a.nodes.length === b.nodes.length && a.nodes.every((node) => {
    const other = b.nodes.find((entry) => entry.id === node.id);
    return other && other.x === node.x && other.y === node.y;
  });
}

async function optionsStorage(page) {
  return page.evaluate(`(() => {
    const keys = Object.keys(localStorage).filter((key) => key.startsWith("cubi:workspace:network-options:v1:"));
    return Object.fromEntries(keys.map((key) => [key, localStorage.getItem(key)]));
  })()`);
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

async function rightClickBlankNetwork(page) {
  const point = await page.evaluate(`(() => {
    const section = document.querySelector("[data-network-view] .cp-network-scroll");
    if (!section) return null;
    const rect = section.getBoundingClientRect();
    // The bottom-right corner of the scroll viewport is picked only if no node or edge owns it.
    for (const [fx, fy] of [[0.98, 0.98], [0.02, 0.98], [0.98, 0.02], [0.5, 0.98]]) {
      const x = rect.left + rect.width * fx;
      const y = rect.top + rect.height * fy;
      const hit = document.elementFromPoint(x, y);
      if (hit && hit.closest("[data-network-view]") && !hit.closest("[data-gantt-activity-id]") && !hit.closest("[data-network-relationship-id]") && !hit.closest("button")) {
        return { x, y, target: hit.className && typeof hit.className === "string" ? hit.className.split(" ")[0] : hit.tagName };
      }
    }
    return null;
  })()`);
  assert(point, "no blank Activity Network area was found for the context menu");
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: point.x, y: point.y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: point.x, y: point.y, button: "right", buttons: 2, clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x, y: point.y, button: "right", buttons: 0, clickCount: 1 });
  await sleep(350);
  return point;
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
  await sleep(800);
}

async function closeMenu(page) {
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
  await sleep(250);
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
    contract: "cubi-activity-network-options-v26.v1",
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
  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(300);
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

    await scenario("01", "View ▸ Activity Network ▸ Activity Network Options opens Help's layout dialog over the painted defaults", async () => {
      const before = await networkState(page);
      assert(before?.present && before.nodeCount > 5, `network not painted: ${JSON.stringify(before)}`);
      assert(before.organize === "top" && before.order === "longest-top", `default options are ${before.organize}/${before.order}`);
      assert(before.showProgress === "true" && before.spacingV === "1" && before.spacingH === "1", `default flags are ${before.showProgress}/${before.spacingV}/${before.spacingH}`);
      assert(before.progressLabels > 0, "default Show Progress paints no status label on any node");
      assert(before.optionsButton, "the network header carries no Options button");
      const parentLabel = await openOptionsFromViewMenu(page);
      const dialog = await dialogState(page);
      assert(dialog?.open, `dialog did not open: ${JSON.stringify(dialog)}`);
      assert(dialog.title === "Activity Network Options", `dialog title is ${JSON.stringify(dialog.title)}`);
      assert(dialog.organize === "top" && dialog.order === "longest-top", `dialog defaults ${dialog.organize}/${dialog.order}`);
      assert(dialog.adjust === false && dialog.alwaysZoom === false && dialog.showProgress === true, `dialog checkboxes ${JSON.stringify(dialog)}`);
      assert(dialog.vertical === "1" && dialog.horizontal === "1", `dialog spacing ${dialog.vertical}/${dialog.horizontal}`);
      for (const needed of ["Apply", "OK", "Cancel"]) {
        assert(dialog.buttons.includes(needed), `dialog buttons are ${JSON.stringify(dialog.buttons)} (missing ${needed})`);
      }
      await capture(page, "01-options-dialog");
      await clickDialogButton(page, "[data-network-options-cancel]");
      const afterCancel = await dialogState(page);
      assert(afterCancel === null, "Cancel did not close the dialog");
      return { parentLabel, dialog, defaults: { organize: before.organize, order: before.order, progress: before.showProgress } };
    });

    await scenario("02", "Apply previews the changed layout while the dialog stays open, OK closes it, and the changed attributes survive a full reload", async () => {
      const before = await networkState(page);
      const openedByHeader = await page.evaluate(`(() => {
        const button = document.querySelector("[data-network-view] [data-network-options-open]");
        if (!button) return false;
        button.click();
        return true;
      })()`);
      assert(openedByHeader, "the network header Options button did not open the dialog");
      await page.waitForSelector("[data-network-options-dialog]", "dialog from header");
      await sleep(300);
      await setDialogField(page, "organize", "centered");
      await setDialogField(page, "order", "shortest-top");
      await setDialogField(page, "adjustToShowAllRelationships", true);
      await setDialogField(page, "showProgress", false);
      await setDialogField(page, "verticalSpacing", 2);
      await setDialogField(page, "horizontalSpacing", 2);
      await clickDialogButton(page, "[data-network-options-apply]");
      const applied = await networkState(page);
      assert(applied.organize === "centered" && applied.order === "shortest-top", `after Apply attributes are ${applied.organize}/${applied.order}`);
      assert(applied.showProgress === "false" && applied.progressLabels === 0, `Show Progress off left ${applied.progressLabels} labels / ${applied.showProgress}`);
      assert(applied.spacingV === "2" && applied.spacingH === "2", `spacing after Apply ${applied.spacingV}/${applied.spacingH}`);
      assert(applied.baseWidth > before.baseWidth && applied.baseHeight > before.baseHeight,
        `spacing 2 did not enlarge the drawing: ${before.baseWidth}x${before.baseHeight} -> ${applied.baseWidth}x${applied.baseHeight}`);
      assert(!samePositions(before, applied), "the box coordinates did not move after Apply");
      const stillOpen = await dialogState(page);
      assert(stillOpen?.open, "Apply closed the dialog; Help says Apply previews the changes");
      await clickDialogButton(page, "[data-network-options-ok]");
      assert((await dialogState(page)) === null, "OK did not close the dialog");
      const stored = await optionsStorage(page);
      const key = Object.keys(stored).find((entry) => entry.includes(PROJECT));
      assert(key, `no network options key was written: ${JSON.stringify(Object.keys(stored))}`);
      const parsed = JSON.parse(stored[key]);
      assert(parsed.organize === "centered" && parsed.order === "shortest-top" && parsed.showProgress === false
        && parsed.verticalSpacing === 2 && parsed.horizontalSpacing === 2 && parsed.adjustToShowAllRelationships === true,
        `stored options are ${JSON.stringify(parsed)}`);
      await page.reload();
      await page.waitForSelector("[data-network-view]", "network after reload");
      await sleep(4000);
      const reloaded = await networkState(page);
      assert(reloaded.organize === "centered" && reloaded.order === "shortest-top" && reloaded.showProgress === "false"
        && reloaded.spacingV === "2" && reloaded.spacingH === "2",
        `reloaded attributes ${JSON.stringify({ organize: reloaded.organize, order: reloaded.order, progress: reloaded.showProgress, v: reloaded.spacingV, h: reloaded.spacingH })}`);
      assert(samePositions(applied, reloaded), "reload moved the boxes the stored options produced");
      await capture(page, "02-options-applied-reloaded");
      return { key, stored: parsed, baseWidth: applied.baseWidth, baseHeight: applied.baseHeight, boxes: applied.nodeCount };
    });

    await scenario("03", "Cancel discards a draft change and leaves the stored options painted", async () => {
      const before = await networkState(page);
      await openOptionsFromViewMenu(page);
      await setDialogField(page, "organize", "top");
      await setDialogField(page, "verticalSpacing", 0.5);
      await clickDialogButton(page, "[data-network-options-cancel]");
      assert((await dialogState(page)) === null, "Cancel did not close the dialog");
      const after = await networkState(page);
      assert(after.organize === before.organize && after.spacingV === before.spacingV,
        `Cancel changed the layout: ${before.organize}/${before.spacingV} -> ${after.organize}/${after.spacingV}`);
      assert(samePositions(before, after), "Cancel moved the boxes");
      return { organize: after.organize, spacingV: after.spacingV };
    });

    await scenario("04", "dragging a box positions it, Reorganize keeps the positioned box and Reorganize All returns it to the calculated layout", async () => {
      const before = await networkState(page);
      const target = "A100";
      const start = nodeOf(before, target);
      assert(!start.positioned, `node ${target} starts positioned; storage was not clean`);
      const dragged = await dragNode(page, target, 72, 48);
      const afterDrag = await networkState(page);
      const moved = nodeOf(afterDrag, target);
      assert(moved.positioned, `node ${target} was not marked positioned after the drag`);
      assert(moved.x !== start.x || moved.y !== start.y, `node ${target} did not move: ${start.x},${start.y} -> ${moved.x},${moved.y}`);
      assert(moved.x >= start.x && moved.y >= start.y, `node ${target} moved against the drag: ${start.x},${start.y} -> ${moved.x},${moved.y}`);
      const blank = await rightClickBlankNetwork(page);
      const menu = await contextMenuState(page);
      assert(menu, `blank-area context menu did not open at ${JSON.stringify(blank)}`);
      assert(menu.label === "Activity Network", `blank-area menu label is ${JSON.stringify(menu.label)}`);
      for (const command of ["network-reorganize", "network-reorganize-all", "network-options"]) {
        assert(menu.commands.includes(command), `blank-area menu misses ${command}: ${JSON.stringify(menu.commands)}`);
      }
      await clickContextCommand(page, "network-reorganize");
      const afterReorganize = await networkState(page);
      const kept = nodeOf(afterReorganize, target);
      assert(kept.positioned && kept.x === moved.x && kept.y === moved.y,
        `Reorganize moved the positioned box: ${moved.x},${moved.y} -> ${kept.x},${kept.y} (positioned=${kept.positioned})`);
      await rightClickBlankNetwork(page);
      await clickContextCommand(page, "network-reorganize-all");
      const afterAll = await networkState(page);
      const cleared = nodeOf(afterAll, target);
      assert(!cleared.positioned, `Reorganize All left ${target} positioned`);
      assert(!(cleared.x === moved.x && cleared.y === moved.y) || (cleared.x === start.x && cleared.y === start.y),
        `Reorganize All did not return ${target} to the layout: ${cleared.x},${cleared.y} (dragged ${moved.x},${moved.y}, start ${start.x},${start.y})`);
      await capture(page, "04-reorganize");
      return { target, start: { x: start.x, y: start.y }, dragged: { x: moved.x, y: moved.y }, kept: { x: kept.x, y: kept.y }, cleared: { x: cleared.x, y: cleared.y } };
    });

    await scenario("05", "with Disable Auto-Reorganization on, an options change holds the painted boxes and Reorganize releases them", async () => {
      await closeMenu(page);
      await focusWorkspace(page);
      const beforeToggle = await autoReorgState(page);
      assert(beforeToggle.present && beforeToggle.checked === false, `auto-reorg switch starts ${JSON.stringify(beforeToggle)}`);
      await pressShiftF12(page);
      const toggled = await autoReorgState(page);
      assert(toggled.checked === true, `Shift+F12 did not turn Disable Auto-Reorganization on: ${JSON.stringify(toggled)}`);
      const heldStart = await networkState(page);
      await openOptionsFromViewMenu(page);
      await setDialogField(page, "verticalSpacing", 3);
      await setDialogField(page, "adjustToShowAllRelationships", false);
      await clickDialogButton(page, "[data-network-options-ok]");
      const afterChange = await networkState(page);
      assert(afterChange.spacingV === "3", `options did not change the attribute: spacingV=${afterChange.spacingV}`);
      assert(samePositions(heldStart, afterChange), "with the switch off, the layout change moved the held boxes");
      await rightClickBlankNetwork(page);
      const menu = await contextMenuState(page);
      assert(menu && menu.commands.includes("network-reorganize"), `blank menu missing after hold: ${JSON.stringify(menu)}`);
      await clickContextCommand(page, "network-reorganize");
      const released = await networkState(page);
      assert(released.spacingV === "3" && !samePositions(heldStart, released),
        "Reorganize did not release the hold and apply the changed spacing");
      await focusWorkspace(page);
      await pressShiftF12(page);
      const backOn = await autoReorgState(page);
      assert(backOn.checked === false, `Shift+F12 did not turn the switch back on: ${JSON.stringify(backOn)}`);
      await capture(page, "05-hold-released");
      return { held: true, releasedChangedBoxes: released.nodes.filter((node) => {
        const old = heldStart.nodes.find((entry) => entry.id === node.id);
        return !old || old.x !== node.x || old.y !== node.y;
      }).length };
    });

    await scenario("06", "options, Reorganize and the hold wrote no schedule, activity or relationship data", async () => {
      const writes = scheduleWrites.splice(0);
      assert(writes.length === 0, `network operations wrote schedule data: ${writes.map((item) => `${item.method} ${item.url}`).join(", ")}`);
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
