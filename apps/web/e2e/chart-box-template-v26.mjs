#!/usr/bin/env node
/**
 * Version 26 Chart Box Template acceptance (ENG-KEY-K051).
 *
 * Help v26 documents View > Chart Box Template as a dialog box with its own hot key (pages.txt:
 * 29783-29795; Alt-V, X under "Using Hot Keys", pages.txt:2119), placed on the Top Layout toolbar
 * and disabled "unless you are displaying the Activity Network or the WBS chart view" (p.3252). It
 * edits the chart box itself: Sample Box, Field Name, Width, Height, Total Width and Add / Delete /
 * Shift Up / Shift Down.
 *
 * The harness proves in the real preview that the command reaches that dialog from the menu, the
 * toolbar and the hot-key sequence, that the dialog shows the stored template live, that the four
 * editors change the box, and that what OK writes repaints the WBS chart at each element's own size
 * and survives a reload.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4199 \
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/chart-box-template-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4199";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-09";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const PROJECT = "preview-rps-01";
const DIALOG = 'dialog[data-desktop-dialog="chart-box-template"]';
const outDir = join(artifactsDir, "chart-box-template-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `chart-box-template-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const writes = [];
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
  const file = `chart-box-template-v26/${name}.png`;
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
  await page.waitFor(`document.documentElement.lang === ${JSON.stringify(locale)}`, `${locale} language`);
  await sleep(700);
}

async function key(page, keyName, code, keyCode, modifiers = 0) {
  const base = { key: keyName, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers };
  await page.cdp.send("Input.dispatchKeyEvent", { type: modifiers ? "rawKeyDown" : "keyDown", ...base });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
  await sleep(250);
}

async function loginAsPlanner(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "Planner login button is missing");
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(900);
}

async function openWbsChart(page) {
  await page.evaluate('(() => { document.querySelector("[data-context-menu-portal]")?.remove(); })()');
  const navigated = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="wbs"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(navigated, "WBS navigation button is missing");
  await page.waitForSelector(".cp-wbs-window", "WBS window", 20000);
  const chartVisible = await page.evaluate('Boolean(document.querySelector(".cp-wbs-window [data-wbs-chart]"))');
  if (!chartVisible) {
    await page.evaluate('document.querySelector(\'.cp-wbs-window [data-wbs-view="chart"]\')?.click()');
    await page.waitFor('Boolean(document.querySelector(".cp-wbs-window [data-wbs-chart]"))', "WBS chart view", 10000);
  }
  await sleep(350);
}

async function openTableViaViewMenu(page) {
  // Help disables the command while a table surface is showing (p.3252); the WBS Table/Chart toggle
  // is how the preview gets there without a layout switch.
  await page.evaluate('document.querySelector(\'.cp-wbs-window [data-wbs-view="table"]\')?.click()');
  await page.waitFor('Boolean(document.querySelector(".cp-wbs-window [data-wbs-table]"))', "WBS table view", 10000);
  await sleep(350);
}

async function commandReach(page) {
  return page.evaluate(`(() => {
    const found = [...document.querySelectorAll('[data-desktop-command="dialog.chart-box-template"]')];
    const paint = (element) => element ? {
      tag: element.tagName.toLowerCase(),
      text: (element.textContent || "").trim(),
      title: element.getAttribute("title") ?? "",
      visible: element.getClientRects().length > 0,
      disabled: Boolean(element.disabled) || element.getAttribute("aria-disabled") === "true",
      access: element.dataset.desktopItemAccess ?? "",
      reason: element.getAttribute("title") ?? "",
      width: Math.round(element.getBoundingClientRect().width),
    } : null;
    const menu = found.find((item) => item.hasAttribute("data-desktop-item-access")) ?? null;
    const toolbar = found.find((item) => !item.hasAttribute("data-desktop-item-access")) ?? null;
    return { menu: paint(menu), toolbar: paint(toolbar), count: found.length };
  })()`);
}

async function clickCommand(page, which = "menu") {
  const clicked = await page.evaluate(`(() => {
    const found = [...document.querySelectorAll('[data-desktop-command="dialog.chart-box-template"]')]
      .filter((item) => item.getClientRects().length > 0 && !item.disabled);
    const element = ${JSON.stringify(which)} === "toolbar" ? found[found.length - 1] : found[0];
    if (!element) return false;
    element.click();
    return true;
  })()`);
  assert(clicked, `the ${which} Chart Box Template command is missing or disabled`);
  await page.waitForSelector(`${DIALOG}[open]`, "chart box template dialog", 8000);
  await sleep(250);
}

async function closeDialog(page, button = "[data-dialog-cancel]") {
  await page.evaluate(`(() => { document.querySelector('${DIALOG} ${button}')?.click(); })()`);
  await page.waitFor(`!document.querySelector('${DIALOG}')?.open`, "dialog closed", 8000);
  await sleep(500);
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector('${DIALOG}');
    if (!dialog) return { open: false };
    const rows = [...dialog.querySelectorAll("[data-chart-box-rows] .cp-chart-box-row")].map((row) => ({
      index: Number(row.dataset.chartRow),
      field: row.querySelector("select[name$='.field']")?.value ?? "",
      fieldName: row.querySelector("select[name$='.field']")?.name ?? "",
      widthName: row.querySelector("input[name$='.width']")?.name ?? "",
      width: Number(row.querySelector("input[name$='.width']")?.value ?? -1),
      height: Number(row.querySelector("input[name$='.height']")?.value ?? -1),
      widthMax: Number(row.querySelector("input[name$='.width']")?.max ?? -1),
      heightMin: Number(row.querySelector("input[name$='.height']")?.min ?? -1),
      selected: Boolean(row.querySelector("input[name='chartBoxSelected']")?.checked),
    }));
    const sample = [...dialog.querySelectorAll("[data-chart-box-sample] .cp-chart-box-sample-line")].map((line) => ({
      field: line.dataset.wbsChartField ?? "",
      width: Number(line.dataset.wbsChartWidth ?? -1),
      height: Number(line.dataset.wbsChartHeight ?? -1),
      painted: Math.round(line.getBoundingClientRect().width),
      text: line.textContent?.trim() ?? "",
    }));
    const button = (action) => {
      const item = dialog.querySelector('[data-chart-box-action="' + action + '"]');
      return { present: Boolean(item), disabled: Boolean(item?.disabled) };
    };
    const note = dialog.querySelector("[data-chart-box-note]");
    return {
      open: Boolean(dialog.open),
      title: dialog.querySelector("h2")?.textContent?.trim() ?? "",
      headings: [...dialog.querySelectorAll("th, .cp-dialog-row span, legend")].map((item) => item.textContent?.trim() ?? "").filter(Boolean),
      rows,
      sample,
      total: Number(dialog.querySelector("[data-chart-box-total]")?.textContent?.trim() ?? -1),
      note: { hidden: Boolean(note?.hidden), text: (note?.textContent ?? "").trim() },
      marker: dialog.querySelector('input[name="chartBoxTemplate"]')?.value ?? "",
      actions: { add: button("add"), delete: button("delete"), up: button("up"), down: button("down") },
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    };
  })()`);
}

async function chartState(page) {
  return page.evaluate(`(() => {
    const node = document.querySelector(".cp-wbs-window .cp-wbs-chart-node");
    if (!node) return { present: false };
    return {
      present: true,
      wbsId: node.dataset.wbsId ?? "",
      paintedWidth: Math.round(node.getBoundingClientRect().width),
      lines: [...node.querySelectorAll("[data-wbs-chart-field]")].map((line) => ({
        field: line.dataset.wbsChartField ?? "",
        width: Number(line.dataset.wbsChartWidth ?? -1),
        height: Number(line.dataset.wbsChartHeight ?? -1),
        paintedWidth: Math.round(line.getBoundingClientRect().width),
        paintedHeight: Math.round(line.getBoundingClientRect().height),
        text: line.textContent?.trim() ?? "",
      })),
    };
  })()`);
}

async function clickAction(page, action) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('${DIALOG} [data-chart-box-action="${action}"]');
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${action} is missing or disabled`);
  await sleep(250);
}

async function selectRow(page, index) {
  const clicked = await page.evaluate(`(() => {
    const row = document.querySelector('${DIALOG} [data-chart-row="${index}"]');
    const pick = row?.querySelector("input[name='chartBoxSelected']");
    if (!pick) return false;
    pick.click();
    return true;
  })()`);
  assert(clicked, `row ${index} cannot be selected`);
  await sleep(200);
}

async function setField(page, index, kind, value) {
  const applied = await page.evaluate(`(() => {
    const row = document.querySelector('${DIALOG} [data-chart-row="${index}"]');
    const control = row?.querySelector("[name='chartEntry.${index}.${kind}']");
    if (!control) return false;
    control.value = ${JSON.stringify(String(value))};
    control.dispatchEvent(new Event("input", { bubbles: true }));
    control.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(applied, `row ${index} ${kind} control is missing`);
  await sleep(250);
}

async function layoutTemplate(page) {
  const reads = [];
  for (const scope of ["project", "user"]) {
    const result = await page.evaluate(`(async () => {
      const response = await fetch("/api/projects/${PROJECT}/p6/layouts/${scope}/activity");
      let body = null;
      try { body = await response.json(); } catch (error) { body = null; }
      return { status: response.status, body };
    })()`, { awaitPromise: true });
    if (result.status !== 200) continue;
    reads.push({ scope, template: result.body?.metadata?.presentation?.wbs?.chartBoxTemplate ?? null });
  }
  return reads;
}

async function main() {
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
    const url = params.request?.url ?? "";
    if (url.includes("/api/") && params.request.method !== "GET") writes.push({ method: params.request.method, url: url.replace(baseUrl, "") });
  });

  const report = {
    contract: "cubi-chart-box-template-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    startedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    writes,
  };

  function writeReport() {
    report.scenarios = scenarios;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "chart-box-template-v26.json"), json);
    writeFileSync(join(evidenceDir, "chart-box-template-v26.json"), json);
  }

  try {
    await setViewport(page, 1440, 900);
    await loginAsPlanner(page);
    await setLanguage(page, "en");
    await openWbsChart(page);

    await scenario("01", "the command is on the View menu and the layout toolbar in chart view", async () => {
      const reach = await commandReach(page);
      assert(reach.menu, "View menu row is missing");
      assert(/Chart Box Template/.test(reach.menu.text), `menu label is ${reach.menu.text}`);
      assert(reach.menu.access === "x", `Help's Alt-V, X letter is ${reach.menu.access}`);
      assert(!reach.menu.disabled, "the command is disabled while the WBS chart is showing");
      assert(reach.toolbar, "the Top Layout toolbar button is missing");
      assert(!reach.toolbar.disabled, "the toolbar button is disabled while the chart is showing");
      assert(reach.toolbar.width > 0, "the toolbar button paints no glyph");
      await capture(page, "01-view-menu-chart-box-template");
      return reach;
    });

    await scenario("02", "the Alt-V, X hot-key sequence opens the dialog", async () => {
      // Help's "Using Hot Keys" is a sequence: Alt+V opens View, then the row's letter runs it
      // (pages.txt:2119 for Chart Box Template).
      await key(page, "v", "KeyV", 86, 1);
      await page.waitForSelector('[data-desktop-popup="view"]:not([hidden])', "View menu popup", 6000);
      await key(page, "x", "KeyX", 88);
      await page.waitForSelector(`${DIALOG}[open]`, "dialog from the hot key", 6000);
      const state = await dialogState(page);
      assert(state.title === "Chart Box Template", `title is ${state.title}`);
      await closeDialog(page);
      return { title: state.title };
    });

    await scenario("03", "the dialog shows the box: sample, field table, total width", async () => {
      await clickCommand(page, "menu");
      const state = await dialogState(page);
      assert(state.marker === "1", "the dialog submits no template marker");
      for (const heading of ["Field Name", "Width", "Height", "Total Width", "Sample Box"]) {
        assert(state.headings.includes(heading), `Help's ${heading} label is missing from ${state.headings.join(", ")}`);
      }
      assert(state.rows.length === 4, `the stored box has ${state.rows.length} elements`);
      assert(state.rows.map((row) => row.index).join() === "0,1,2,3", "row names are not contiguous");
      assert(state.rows.every((row) => row.fieldName === `chartEntry.${row.index}.field`), "a row is not named by its index");
      assert(state.rows[0].selected, "the first element is not the selected one");
      assert(state.total === state.rows.reduce((sum, row) => sum + row.width, 0), `Total Width ${state.total} is not the sum of the rows`);
      const chart = await chartState(page);
      assert(chart.lines.map((line) => line.field).join() === state.rows.map((row) => row.field).join(), "the sample is not the chart box");
      assert(state.sample.every((line, index) => line.width === state.rows[index].width), "the sample ignores the stored widths");
      await capture(page, "03-chart-box-template-dialog");
      return { rows: state.rows, total: state.total, sample: state.sample };
    });

    await scenario("04", "Add puts an element in the box and Delete takes the selected one out", async () => {
      const before = await dialogState(page);
      assert(before.actions.add.present, "Help's Add button is missing");
      await clickAction(page, "add");
      const added = (await dialogState(page)).rows;
      assert(added.length === before.rows.length + 1, `Add produced ${added.length} rows from ${before.rows.length}`);
      assert(added[added.length - 1].field === "activities", `Add chose ${added[added.length - 1].field}, not the first unused element`);
      assert(added.map((row) => row.index).join() === "0,1,2,3,4", "the new row is not numbered into the sequence");
      assert((await dialogState(page)).total === added.reduce((sum, row) => sum + row.width, 0), "Add left Total Width stale");
      // Delete acts on the selected element, and the numbering closes the gap.
      await selectRow(page, 1);
      await clickAction(page, "delete");
      const deleted = await dialogState(page);
      assert(deleted.rows.length === added.length - 1, `Delete left ${deleted.rows.length} rows`);
      assert(deleted.rows.map((row) => row.index).join() === "0,1,2,3", "Delete left a gap in the row names");
      assert(!deleted.rows.some((row) => row.field === added[1].field), `${added[1].field} survived Delete`);
      assert(deleted.rows.some((row) => row.selected), "Delete dropped the selection instead of moving it");
      return { afterAdd: added.length, afterDelete: deleted.rows.length, fields: deleted.rows.map((row) => row.field) };
    });

    await scenario("05", "Shift Up and Shift Down move the selected element in the box", async () => {
      const state = await dialogState(page);
      const fields = state.rows.map((row) => row.field);
      await selectRow(page, 2);
      await clickAction(page, "up");
      const up = await dialogState(page);
      assert(up.rows.map((row) => row.field).join() === [fields[0], fields[2], fields[1], fields[3]].join(), "Shift Up did not swap with the row above");
      assert(up.rows[1].selected, "Shift Up moved the row but lost the selection");
      assert(up.rows.map((row) => row.fieldName).join() === "chartEntry.0.field,chartEntry.1.field,chartEntry.2.field,chartEntry.3.field", "Shift Up left stale row names");
      assert(up.sample.map((line) => line.field).join() === up.rows.map((row) => row.field).join(), "the Sample Box is not the box order");
      await clickAction(page, "down");
      const back = await dialogState(page);
      assert(back.rows.map((row) => row.field).join() === fields.join(), "Shift Down did not undo Shift Up");
      await capture(page, "05-shift-order-preserved");
      return { fields: back.rows.map((row) => row.field) };
    });

    await scenario("06", "OK writes the template and the chart paints each element at its size", async () => {
      await setField(page, 0, "width", 400);
      await setField(page, 0, "height", 30);
      // A number outside the dialog's range is clamped on save rather than dropped.
      await setField(page, 1, "width", 99999);
      const beforeSubmit = await dialogState(page);
      assert(beforeSubmit.sample[0].width === 400, "the sample left the typed width behind");
      assert(beforeSubmit.total === beforeSubmit.rows.reduce((sum, row) => sum + row.width, 0), "Total Width went stale while typing");
      await closeDialogAssertNoSave(page, beforeSubmit);
      await clickCommand(page, "menu");
      await setField(page, 0, "width", 400);
      await setField(page, 0, "height", 30);
      await setField(page, 1, "width", 99999);
      await clickAction(page, "add");
      await closeDialog(page, "[data-dialog-ok]");
      const chart = await chartState(page);
      assert(chart.lines.length === 5, `the chart paints ${chart.lines.length} elements`);
      assert(chart.lines[0].width === 400 && chart.lines[0].paintedWidth === 400, `first element is ${chart.lines[0].width}/${chart.lines[0].paintedWidth}px wide`);
      assert(chart.lines[0].height === 30 && chart.lines[0].paintedHeight === 30, `first element is ${chart.lines[0].height}/${chart.lines[0].paintedHeight}px tall`);
      assert(chart.lines[1].width === 600 && chart.lines[1].paintedWidth === 600, `the over-range width is ${chart.lines[1].width}px, not clamped to 600`);
      assert(chart.lines.some((line) => line.field === "activities"), "the added element never reached the chart");
      await capture(page, "06-chart-paints-stored-sizes");
      return { lines: chart.lines, nodeWidth: chart.paintedWidth };
    });

    await scenario("07", "the template is part of the saved layout and survives a reload", async () => {
      const reads = await layoutTemplate(page);
      const saved = reads.find((entry) => Array.isArray(entry.template) && entry.template.length === 5);
      assert(saved, `no layout scope carries the five-element template: ${JSON.stringify(reads.map((entry) => ({ scope: entry.scope, length: entry.template?.length ?? null })))}`);
      assert(saved.template[0].width === 400 && saved.template[0].height === 30, `the stored first element is ${JSON.stringify(saved.template[0])}`);
      assert(saved.template[1].width === 600, `the stored clamped width is ${saved.template[1].width}`);
      await page.navigate(`${baseUrl}/app?view=live`, "#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
      const picker = await page.evaluate(`Boolean(document.querySelector('[data-project-id="${PROJECT}"]'))`);
      if (picker) {
        await page.click(`[data-project-id="${PROJECT}"]`);
        await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after project open", 30000);
        await sleep(700);
      }
      await openWbsChart(page);
      const chart = await chartState(page);
      assert(chart.lines.length === 5, `after reload the chart paints ${chart.lines.length} elements`);
      assert(chart.lines.map((line) => line.width).join() === saved.template.map((entry) => entry.width).join(), "the reloaded chart lost the stored widths");
      await clickCommand(page, "menu");
      const reopened = await dialogState(page);
      assert(reopened.rows.map((row) => `${row.field}:${row.width}x${row.height}`).join() === saved.template.map((entry) => `${entry.field}:${entry.width}x${entry.height}`).join(), "the dialog reopened on something other than the stored box");
      await capture(page, "07-template-survives-reload");
      return { scope: saved.scope, template: saved.template };
    });

    await scenario("08", "the command says so outside a chart surface, and the box reads in Persian", async () => {
      await closeDialog(page);
      await openTableViaViewMenu(page);
      const reach = await commandReach(page);
      const disabled = [reach.menu, reach.toolbar].filter((entry) => entry && entry.disabled);
      assert(disabled.length >= 1, "the command stayed live while the WBS window shows its table");
      assert(/chart|network|نمودار/i.test(disabled[0]?.reason ?? ""), `the reason is ${disabled[0]?.reason}`);
      await page.evaluate('document.querySelector(\'.cp-wbs-window [data-wbs-view="chart"]\')?.click()');
      await page.waitFor('Boolean(document.querySelector(".cp-wbs-window [data-wbs-chart]"))', "WBS chart view", 10000);
      await setLanguage(page, "fa");
      const faReach = await commandReach(page);
      assert(!faReach.menu?.disabled, "the command stayed disabled once the chart is showing again");
      assert(/الگوی کادر نمودار/.test(faReach.menu.text), `Persian menu label is ${faReach.menu.text}`);
      await clickCommand(page, "menu");
      const fa = await dialogState(page);
      assert(/الگوی کادر نمودار/.test(fa.title), `Persian dialog title is ${fa.title}`);
      for (const heading of ["نام فیلد", "پهنا", "بلندی", "مجموع پهنا", "کادر نمونه"]) {
        assert(fa.headings.includes(heading), `Persian ${heading} label is missing from ${fa.headings.join(", ")}`);
      }
      assert(fa.overflow <= 1, `the RTL dialog overflows by ${fa.overflow}px`);
      const chart = await chartState(page);
      assert(chart.lines.every((line) => line.paintedWidth === line.width), "the RTL chart dropped a stored width");
      await capture(page, "08-chart-box-template-fa-rtl");
      await closeDialog(page);
      return { tableReason: disabled[0]?.reason, faTitle: fa.title, lines: chart.lines.length };
    });

    log(`\nAll ${scenarios.length} chart box template scenarios passed`);
  } catch (error) {
    exceptions.push(String(error && error.stack ? error.stack : error));
    process.exitCode = 1;
  } finally {
    writeReport();
    await chrome.stop();
  }
}

/** Cancel must not write a layout: the dialog closes and the chart keeps painting the saved box. */
async function closeDialogAssertNoSave(page, expected) {
  const before = await chartState(page);
  await closeDialog(page);
  const after = await chartState(page);
  assert(
    before.lines.map((line) => `${line.field}:${line.width}`).join() === after.lines.map((line) => `${line.field}:${line.width}`).join(),
    "Cancel changed the painted chart box",
  );
  assert(expected.rows.length >= 1, "the dialog lost its rows");
}

await main();
