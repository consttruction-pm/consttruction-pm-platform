#!/usr/bin/env node
/**
 * ACT-013 browser witness: the Activity Box Template tab, fields, width and Font & Colors.
 *
 * Help v26 authority (engineering-v26/pages.txt):
 * - Ch.7 "Customize the activity box layout" (:18901-18924, printed p.23 of 48) and "Change
 *   activity box fonts and colors" (:18926-18939) and "Select the activity box layout"
 *   (:18941-18948): the Activity Box Template tab selects a predefined box layout, edits the box
 *   fields (Field Name, Width, Height, move up/down, Delete), sets the Total Width, Font, Back
 *   Color and Box Color, and previews with Apply ("To preview your changes, click Apply.").
 * - Ch.14 "Activity Box Template tab - Activity Network Options dialog box" (:28144-28156) and
 *   "Activity Network Options dialog box" (:28323-28335): the dialog has the Activity Box Template
 *   and Activity Network Layout tabs, Apply, OK and Cancel.
 *
 * The unit suites prove the pure functions (`workspace-network-box-template.test.ts`,
 * `workspace-network-layout.test.ts`); this file proves the served part on the full-stack preview:
 * that the dialog carries both tabs, that Default and Compact presets paint their fields and the
 * live sample, that Add / Delete / Move Up / Move Down and the Width / Height / Total Width /
 * Font / Back Color / Box Color inputs preview on Apply and persist on OK, that the network
 * renderer paints the template fields, font and colours and sizes its boxes so none overlap, that
 * Cancel discards a draft, and that older stored options without a template upgrade to Default.
 * Nothing is mocked: the runtime is `ensurePreview` (a temporary SQLite preview on a free port
 * with `--reset`), the session is the product's admin persona, and every asserted value is painted
 * in the DOM or read back from localStorage. The report lands in the gitignored `e2e/artifacts/`
 * tree, per the owner's 2026-12-18 directive.
 *
 * Usage:
 *   CUBI_PYTHON="<abs interpreter>" node apps/web/e2e/activity-box-template-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4173 node apps/web/e2e/activity-box-template-v26.mjs
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, artifactsDir, gitHead, launchChrome, waitForHttp } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const suiteName = "activity-box-template-v26";
const outDir = join(artifactsDir, suiteName);
mkdirSync(outDir, { recursive: true });

const PROJECT = "preview-rps-01";
const FIELD_OPTIONS = ["id", "code", "name", "progress", "start", "finish", "duration", "total_float", "critical"];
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

async function openOptionsFromHeader(page) {
  const opened = await page.evaluate(`(() => {
    const button = document.querySelector("[data-network-view] [data-network-options-open]");
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(opened, "the network header Options button is missing");
  await page.waitForSelector("[data-network-options-dialog]", "dialog from header");
  await sleep(350);
}

async function selectTab(page, tab) {
  const selected = await page.evaluate(`(() => {
    const button = document.querySelector('[data-network-options-tab=' + JSON.stringify(${JSON.stringify(tab)}) + ']');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(selected, `tab ${tab} is missing`);
  await sleep(250);
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector("[data-network-options-dialog]");
    if (!dialog) return null;
    const visiblePanel = [...dialog.querySelectorAll("[data-network-options-panel]")]
      .find((panel) => !panel.hidden);
    const box = dialog.querySelector('[data-network-options-panel="box-template"]');
    const rows = box ? [...box.querySelectorAll("[data-network-box-field-row]")] : [];
    const sample = box?.querySelector("[data-network-box-sample]");
    const sampleRect = sample?.querySelector("rect");
    return {
      open: Boolean(dialog.open) || dialog.hasAttribute("open"),
      tabs: [...dialog.querySelectorAll("[data-network-options-tab]")].map((tab) => ({
        id: tab.getAttribute("data-network-options-tab"),
        selected: tab.getAttribute("aria-selected"),
        label: (tab.textContent || "").replace(/\\s+/g, " ").trim(),
      })),
      activePanel: visiblePanel ? visiblePanel.getAttribute("data-network-options-panel") : null,
      preset: box?.querySelector("[data-network-box-preset]")?.value ?? null,
      presetOptions: box ? [...box.querySelectorAll("[data-network-box-preset] option")].map((option) => option.value) : [],
      fields: rows.map((row) => ({
        field: row.querySelector("[data-network-box-field]")?.value ?? null,
        widths: row.querySelector("[data-network-box-field-width]")?.value ?? null,
        heights: row.querySelector("[data-network-box-field-height]")?.value ?? null,
        upDisabled: Boolean(row.querySelector('[data-network-box-move="up"]')?.disabled),
        downDisabled: Boolean(row.querySelector('[data-network-box-move="down"]')?.disabled),
        deleteDisabled: Boolean(row.querySelector("[data-network-box-delete]")?.disabled),
      })),
      fieldOptions: rows.length
        ? [...rows[0].querySelectorAll("[data-network-box-field] option")].map((option) => option.value)
        : [],
      addDisabled: Boolean(box?.querySelector("[data-network-box-add]")?.disabled),
      totalWidth: box?.querySelector("[data-network-box-total-width]")?.value ?? null,
      font: box?.querySelector("[data-network-box-font]")?.value ?? null,
      fonts: box ? [...box.querySelectorAll("[data-network-box-font] option")].map((option) => option.value) : [],
      back: box?.querySelector("[data-network-box-back]")?.value?.toLowerCase() ?? null,
      boxColor: box?.querySelector("[data-network-box-box]")?.value?.toLowerCase() ?? null,
      sample: sample ? {
        width: Number(sample.getAttribute("width")),
        height: Number(sample.getAttribute("height")),
        background: sample.style.backgroundColor,
        fill: sampleRect?.style.fill ?? "",
        texts: [...sample.querySelectorAll("[data-network-box-sample-field]")].map((text) => ({
          field: text.getAttribute("data-network-box-sample-field"),
          text: (text.textContent || "").trim(),
          font: text.style.fontFamily,
        })),
      } : null,
      buttons: [...dialog.querySelectorAll("button")].map((button) => (button.textContent || "").trim()),
    };
  })()`);
}

async function setDialogValue(page, selector, value, kind = "change") {
  const changed = await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) return false;
    element.value = ${JSON.stringify(value)};
    if (element.value !== ${JSON.stringify(value)}) return false;
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `${selector} did not accept ${JSON.stringify(value)} (${kind})`);
  await sleep(kind === "render" ? 300 : 150);
}

async function clickInDialog(page, selector) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(selector)});
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${selector} is missing or disabled`);
  await sleep(900);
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
          text: (text.textContent || "").trim(),
          font: text.style.fontFamily,
        })),
      };
    });
    return {
      present: true,
      template: section.getAttribute("data-network-box-template"),
      boxWidth: Number(section.getAttribute("data-network-box-width")),
      boxHeight: Number(section.getAttribute("data-network-box-height")),
      background: scroll?.style.backgroundColor ?? "",
      nodes,
    };
  })()`);
}

function overlaps(nodes) {
  let count = 0;
  for (let i = 0; i < nodes.length; i += 1) {
    for (let j = i + 1; j < nodes.length; j += 1) {
      const a = nodes[i];
      const b = nodes[j];
      const separate = a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y;
      if (!separate) count += 1;
    }
  }
  return count;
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
    contract: "cubi-activity-box-template-v26.v1",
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
  let optionsKey = null;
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

    await scenario("01", "Activity Network Options carries Help's two tabs, and the Activity Box Template tab opens on the painted Default preset", async () => {
      const before = await networkState(page);
      assert(before?.present && before.nodes.length > 5, `network not painted: ${JSON.stringify(before?.nodes?.length)}`);
      assert(before.template === "default" && before.boxWidth === 190 && before.boxHeight === 62,
        `default network template ${JSON.stringify({ template: before.template, w: before.boxWidth, h: before.boxHeight })}`);
      for (const node of before.nodes) {
        assert(node.width === 190 && node.height === 62, `node ${node.id} box is ${node.width}x${node.height}`);
        assert(node.fields.map((entry) => entry.field).join(",") === "id,name",
          `node ${node.id} fields are ${node.fields.map((entry) => entry.field).join(",")}`);
        assert(node.fields[0].text === node.id, `node ${node.id} id text is ${JSON.stringify(node.fields[0].text)}`);
        assert(node.fields.every((entry) => entry.text.length > 0), `node ${node.id} paints an empty field`);
        assert(node.fields.every((entry) => entry.font.includes("monospace")), `node ${node.id} font ${JSON.stringify(node.fields[0].font)}`);
      }
      assert(overlaps(before.nodes) === 0, `the default layout overlaps ${overlaps(before.nodes)} box pairs`);
      await openOptionsFromViewMenu(page);
      const opened = await dialogState(page);
      assert(opened?.open, "dialog did not open");
      assert(opened.tabs.map((tab) => tab.id).join(",") === "box-template,layout",
        `tabs are ${JSON.stringify(opened.tabs)}`);
      assert(opened.tabs[0].label === "Activity Box Template" && opened.tabs[1].label === "Activity Network Layout",
        `tab labels are ${JSON.stringify(opened.tabs.map((tab) => tab.label))}`);
      assert(opened.activePanel === "layout" && opened.tabs[1].selected === "true",
        `dialog does not open on the layout tab: ${opened.activePanel}`);
      await selectTab(page, "box-template");
      const box = await dialogState(page);
      assert(box.activePanel === "box-template" && box.tabs[0].selected === "true",
        `box tab did not activate: ${JSON.stringify(box.tabs)}`);
      assert(box.preset === "default" && box.presetOptions.join(",") === "default,compact,custom",
        `preset select is ${box.preset} / ${JSON.stringify(box.presetOptions)}`);
      assert(JSON.stringify(box.fields) === JSON.stringify([
        { field: "id", widths: "150", heights: "18", upDisabled: true, downDisabled: false, deleteDisabled: false },
        { field: "name", widths: "170", heights: "18", upDisabled: false, downDisabled: true, deleteDisabled: false },
      ]), `default field rows are ${JSON.stringify(box.fields)}`);
      assert(box.fieldOptions.join(",") === FIELD_OPTIONS.join(","), `field options are ${JSON.stringify(box.fieldOptions)}`);
      assert(box.totalWidth === "190" && box.font === "ui-monospace" && box.fonts.includes("Courier New"),
        `default template values ${JSON.stringify({ totalWidth: box.totalWidth, font: box.font, fonts: box.fonts })}`);
      assert(box.back === "#f7f9fb" && box.boxColor === "#ffffff", `default colours ${box.back}/${box.boxColor}`);
      assert(box.sample && box.sample.width === 190 && box.sample.height === 62,
        `sample size ${JSON.stringify(box.sample)}`);
      assert(box.sample.texts.map((entry) => `${entry.field}=${entry.text}`).join(",") === "id=A100,name=Sample activity",
        `sample texts are ${JSON.stringify(box.sample.texts)}`);
      for (const needed of ["Apply", "OK", "Cancel"]) {
        assert(box.buttons.includes(needed), `dialog buttons are ${JSON.stringify(box.buttons)} (missing ${needed})`);
      }
      await capture(page, "01-box-template-dialog");
      await clickDialogButton(page, "[data-network-options-cancel]");
      assert((await dialogState(page)) === null, "Cancel did not close the dialog");
      return { tabs: box.tabs.map((tab) => tab.label), fields: box.fields.map((entry) => entry.field), sample: box.sample.texts };
    });

    await scenario("02", "Compact and Default presets repaint their fields and sample on Apply while the dialog stays open, and Cancel discards a compact draft", async () => {
      await openOptionsFromHeader(page);
      await selectTab(page, "box-template");
      await setDialogValue(page, "[data-network-box-preset]", "compact", "render");
      const compact = await dialogState(page);
      assert(compact.preset === "compact", `preset select is ${compact.preset}`);
      assert(compact.fields.length === 1 && compact.fields[0].field === "id" && compact.fields[0].widths === "140" && compact.fields[0].heights === "18",
        `compact fields are ${JSON.stringify(compact.fields)}`);
      assert(compact.totalWidth === "170" && compact.sample.width === 170 && compact.sample.height === 62,
        `compact width ${compact.totalWidth} / sample ${compact.sample.width}x${compact.sample.height}`);
      assert(compact.sample.texts.length === 1 && compact.sample.texts[0].text === "A100",
        `compact sample texts ${JSON.stringify(compact.sample.texts)}`);
      await clickDialogButton(page, "[data-network-options-apply]");
      const appliedCompact = await networkState(page);
      assert(appliedCompact.template === "compact" && appliedCompact.boxWidth === 170 && appliedCompact.boxHeight === 62,
        `compact network ${appliedCompact.template} ${appliedCompact.boxWidth}x${appliedCompact.boxHeight}`);
      assert(appliedCompact.nodes.every((node) => node.width === 170 && node.height === 62 && node.fields.length === 1 && node.fields[0].field === "id"),
        "Compact did not repaint every node with its single ID field and 170x62 box");
      assert((await dialogState(page))?.open === true, "Apply closed the dialog");
      await setDialogValue(page, "[data-network-box-preset]", "default", "render");
      const restored = await dialogState(page);
      assert(restored.fields.map((entry) => entry.field).join(",") === "id,name" && restored.totalWidth === "190",
        `Default preset did not restore its fields: ${JSON.stringify(restored.fields)}`);
      await clickDialogButton(page, "[data-network-options-apply]");
      const appliedDefault = await networkState(page);
      assert(appliedDefault.template === "default" && appliedDefault.boxWidth === 190 && appliedDefault.boxHeight === 62
        && appliedDefault.nodes.every((node) => node.fields.map((entry) => entry.field).join(",") === "id,name"),
        "Default preset did not repaint the default template");
      assert(overlaps(appliedDefault.nodes) === 0, `default template overlaps ${overlaps(appliedDefault.nodes)} box pairs`);
      await setDialogValue(page, "[data-network-box-preset]", "compact", "render");
      assert((await dialogState(page)).preset === "compact", "compact draft was not selected before Cancel");
      await clickDialogButton(page, "[data-network-options-cancel]");
      assert((await dialogState(page)) === null, "Cancel did not close the dialog");
      const afterCancel = await networkState(page);
      assert(afterCancel.template === "default" && afterCancel.boxWidth === 190 && afterCancel.boxHeight === 62,
        `Cancel kept the compact draft: ${afterCancel.template} ${afterCancel.boxWidth}x${afterCancel.boxHeight}`);
      await capture(page, "02-presets");
      return { compact: { width: 170, height: 62, fields: 1 }, restored: { width: 190, height: 62, fields: 2 } };
    });

    await scenario("03", "custom field rows, Total Width and Font & Colors preview on Apply, persist on OK, size every box without overlap and survive a reload", async () => {
      await openOptionsFromViewMenu(page);
      await selectTab(page, "box-template");
      await selectTab(page, "box-template");
      await clickInDialog(page, "[data-network-box-add]");
      let draft = await dialogState(page);
      assert(draft.preset === "custom" && draft.fields.map((entry) => entry.field).join(",") === "id,name,code",
        `first Add produced ${JSON.stringify(draft.fields)} / preset ${draft.preset}`);
      await clickInDialog(page, "[data-network-box-add]");
      draft = await dialogState(page);
      assert(draft.fields.map((entry) => entry.field).join(",") === "id,name,code,progress",
        `second Add produced ${JSON.stringify(draft.fields.map((entry) => entry.field))}`);
      await clickInDialog(page, '[data-network-box-move="down"][data-index="2"]');
      draft = await dialogState(page);
      assert(draft.fields.map((entry) => entry.field).join(",") === "id,name,progress,code",
        `Move Down produced ${JSON.stringify(draft.fields.map((entry) => entry.field))}`);
      assert(draft.fields[0].upDisabled === true && draft.fields[3].downDisabled === true,
        "the first row's Move Up or the last row's Move Down is not disabled");
      await clickInDialog(page, '[data-network-box-move="up"][data-index="2"]');
      draft = await dialogState(page);
      assert(draft.fields.map((entry) => entry.field).join(",") === "id,progress,name,code",
        `Move Up produced ${JSON.stringify(draft.fields.map((entry) => entry.field))}`);
      await clickInDialog(page, '[data-network-box-delete][data-index="2"]');
      draft = await dialogState(page);
      assert(draft.fields.map((entry) => entry.field).join(",") === "id,progress,code",
        `Delete produced ${JSON.stringify(draft.fields.map((entry) => entry.field))}`);
      await setDialogValue(page, '[data-network-box-field][data-index="2"]', "duration");
      await setDialogValue(page, '[data-network-box-field-width][data-index="0"]', "200");
      await setDialogValue(page, '[data-network-box-field-height][data-index="1"]', "26");
      await setDialogValue(page, '[data-network-box-field-width][data-index="2"]', "160");
      await setDialogValue(page, '[data-network-box-field-height][data-index="2"]', "20");
      await setDialogValue(page, "[data-network-box-total-width]", "240");
      await setDialogValue(page, "[data-network-box-font]", "Courier New");
      await setDialogValue(page, "[data-network-box-back]", "#eef2f6");
      await setDialogValue(page, "[data-network-box-box]", "#dde6ee");
      const edited = await dialogState(page);
      assert(JSON.stringify(edited.fields.map((entry) => [entry.field, entry.widths, entry.heights])) === JSON.stringify([
        ["id", "200", "18"], ["progress", "150", "26"], ["duration", "160", "20"],
      ]), `edited field rows are ${JSON.stringify(edited.fields)}`);
      assert(edited.totalWidth === "240" && edited.font === "Courier New" && edited.back === "#eef2f6" && edited.boxColor === "#dde6ee",
        `edited template controls ${JSON.stringify({ totalWidth: edited.totalWidth, font: edited.font, back: edited.back, box: edited.boxColor })}`);
      assert(edited.sample.width === 240 && edited.sample.height === 84,
        `edited sample size is ${edited.sample.width}x${edited.sample.height} (expected 240x84)`);
      assert(edited.sample.texts.map((entry) => `${entry.field}=${entry.text}`).join(",") === "id=A100,progress=50%,duration=5d",
        `edited sample texts are ${JSON.stringify(edited.sample.texts)}`);
      assert(edited.sample.background === "rgb(238, 242, 246)" && edited.sample.fill === "rgb(221, 230, 238)",
        `edited sample colours ${edited.sample.background} / ${edited.sample.fill}`);

      await clickDialogButton(page, "[data-network-options-apply]");
      const applied = await networkState(page);
      assert(applied.template === "custom" && applied.boxWidth === 240 && applied.boxHeight === 84,
        `applied network template ${applied.template} ${applied.boxWidth}x${applied.boxHeight}`);
      assert(applied.background === "rgb(238, 242, 246)", `network back colour is ${JSON.stringify(applied.background)}`);
      for (const node of applied.nodes) {
        assert(node.width === 240 && node.height === 84, `node ${node.id} box is ${node.width}x${node.height}`);
        assert(node.fields.map((entry) => entry.field).join(",") === "id,progress,duration",
          `node ${node.id} fields are ${node.fields.map((entry) => entry.field).join(",")}`);
        assert(node.fields.every((entry) => entry.text.length > 0), `node ${node.id} paints an empty field`);
        assert(node.fields.every((entry) => entry.font.includes("Courier New")), `node ${node.id} font ${JSON.stringify(node.fields[0].font)}`);
        assert(node.fields[0].text === node.id, `node ${node.id} id text is ${JSON.stringify(node.fields[0].text)}`);
        assert(node.fill === "rgb(221, 230, 238)", `node ${node.id} box fill is ${JSON.stringify(node.fill)}`);
      }
      assert(overlaps(applied.nodes) === 0, `the template-sized layout overlaps ${overlaps(applied.nodes)} box pairs`);
      assert((await dialogState(page))?.open === true, "Apply closed the dialog");
      await clickDialogButton(page, "[data-network-options-ok]");
      assert((await dialogState(page)) === null, "OK did not close the dialog");

      const stored = await optionsStorage(page);
      optionsKey = Object.keys(stored).find((key) => key.includes(PROJECT)) ?? null;
      assert(optionsKey, `no network options key was written: ${JSON.stringify(Object.keys(stored))}`);
      const parsed = JSON.parse(stored[optionsKey]);
      assert(JSON.stringify(parsed.boxTemplate) === JSON.stringify({
        preset: "custom",
        fields: [
          { field: "id", width: 200, height: 18 },
          { field: "progress", width: 150, height: 26 },
          { field: "duration", width: 160, height: 20 },
        ],
        totalWidth: 240,
        fontFamily: "Courier New",
        backColor: "#eef2f6",
        boxColor: "#dde6ee",
      }), `stored boxTemplate is ${JSON.stringify(parsed.boxTemplate)}`);

      await page.reload();
      await page.waitForSelector("[data-network-view]", "network after reload");
      await sleep(4000);
      const reloaded = await networkState(page);
      assert(reloaded.template === "custom" && reloaded.boxWidth === 240 && reloaded.boxHeight === 84
        && reloaded.background === "rgb(238, 242, 246)",
        `reloaded network template ${reloaded.template} ${reloaded.boxWidth}x${reloaded.boxHeight} ${reloaded.background}`);
      assert(reloaded.nodes.every((node) => node.width === 240 && node.height === 84
        && node.fields.map((entry) => entry.field).join(",") === "id,progress,duration"
        && node.fields.every((entry) => entry.font.includes("Courier New"))
        && node.fill === "rgb(221, 230, 238)"), "reloaded nodes lost the stored template");
      assert(overlaps(reloaded.nodes) === 0, `the reloaded layout overlaps ${overlaps(reloaded.nodes)} box pairs`);
      assert(samePositions(applied, reloaded), "reload moved the boxes the stored template produced");
      await capture(page, "03-template-applied-reloaded");
      return {
        key: optionsKey,
        stored: parsed.boxTemplate,
        box: { width: applied.boxWidth, height: applied.boxHeight },
        nodes: applied.nodes.length,
        sampleTexts: edited.sample.texts.map((entry) => entry.text),
      };
    });

    await scenario("04", "Cancel discards a Box Template draft and leaves the stored template painted", async () => {
      const before = await networkState(page);
      await openOptionsFromHeader(page);
      await selectTab(page, "box-template");
      await setDialogValue(page, "[data-network-box-preset]", "compact", "render");
      await setDialogValue(page, "[data-network-box-back]", "#112233");
      assert((await dialogState(page)).preset === "compact", "compact draft was not selected before Cancel");
      await clickDialogButton(page, "[data-network-options-cancel]");
      assert((await dialogState(page)) === null, "Cancel did not close the dialog");
      const after = await networkState(page);
      assert(after.template === before.template && after.boxWidth === before.boxWidth && after.boxHeight === before.boxHeight
        && after.background === before.background, "Cancel changed the painted template");
      assert(samePositions(before, after), "Cancel moved the boxes");
      return { template: after.template, box: `${after.boxWidth}x${after.boxHeight}`, background: after.background };
    });

    await scenario("05", "older stored options without a box template upgrade to the Default preset instead of failing", async () => {
      assert(optionsKey, "no stored options key from scenario 03");
      const downgraded = await page.evaluate(`(() => {
        const key = ${JSON.stringify(optionsKey)};
        const current = JSON.parse(localStorage.getItem(key) || "{}");
        delete current.boxTemplate;
        localStorage.setItem(key, JSON.stringify(current));
        return { keys: Object.keys(current), raw: localStorage.getItem(key) };
      })()`);
      assert(!("boxTemplate" in JSON.parse(downgraded.raw)), `the legacy payload still has boxTemplate: ${downgraded.raw}`);
      await page.reload();
      await page.waitForSelector("[data-network-view]", "network after legacy reload");
      await sleep(4000);
      const upgraded = await networkState(page);
      assert(upgraded.template === "default" && upgraded.boxWidth === 190 && upgraded.boxHeight === 62,
        `legacy options upgraded to ${upgraded.template} ${upgraded.boxWidth}x${upgraded.boxHeight}`);
      assert(upgraded.nodes.every((node) => node.width === 190 && node.height === 62
        && node.fields.map((entry) => entry.field).join(",") === "id,name"),
        "legacy options did not repaint the Default template fields");
      assert(overlaps(upgraded.nodes) === 0, `the upgraded layout overlaps ${overlaps(upgraded.nodes)} box pairs`);
      await openOptionsFromViewMenu(page);
      await selectTab(page, "box-template");
      const dialog = await dialogState(page);
      assert(dialog.preset === "default" && dialog.fields.map((entry) => entry.field).join(",") === "id,name"
        && dialog.totalWidth === "190" && dialog.font === "ui-monospace",
        `the upgraded dialog is ${JSON.stringify({ preset: dialog.preset, fields: dialog.fields, totalWidth: dialog.totalWidth })}`);
      await clickDialogButton(page, "[data-network-options-cancel]");
      await capture(page, "05-legacy-upgraded");
      return { legacyKeys: downgraded.keys, upgraded: { template: upgraded.template, width: upgraded.boxWidth, height: upgraded.boxHeight } };
    });

    await scenario("06", "the template work wrote no schedule, activity or relationship data and the run recorded no faults", async () => {
      const writes = scheduleWrites.splice(0);
      assert(writes.length === 0, `template operations wrote schedule data: ${writes.map((item) => `${item.method} ${item.url}`).join(", ")}`);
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
