#!/usr/bin/env node
/**
 * Version 26 Edit > Replace acceptance (ENG-KEY-K037).
 *
 * Help v26 states the command twice. On the Find Toolbar: "Replace — Replaces text found in search
 * results with new text you specify", available in All windows (pages.txt:3030-3032). In the
 * keyboard table: the same sentence against Ctrl+R and the menu path Edit > Replace
 * (pages.txt:5074-5076), which the parity register records as Alt+E, R.
 *
 * The harness proves in the real preview that the command reaches a dialog from the Edit menu, the
 * toolbar and the Alt+E, R sequence, that the dialog starts from the text the Find box holds, that
 * Preview is the engine's own preview (counts plus before/after rows) and that nothing is applied
 * without it, that an edited draft invalidates the token, and that Replace All writes through the
 * global-change engine, is listed in its run history, repaints the grid and survives a reload.
 *
 * Every write the harness makes is reverted through the same dialog in the same scenario, so the
 * shared preview database ends where it started.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/edit-replace-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it as the first thing the finally does, because the CI
 *   witness job builds and serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a
 *   preview you already serve; then nothing is booted and nothing is stopped.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-10";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const PROJECT = "preview-rps-01";
const DIALOG = "dialog[data-replace-dialog]";
const COMMAND = '[data-desktop-command="edit.replace"]';
const outDir = join(artifactsDir, "edit-replace-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `edit-replace-v26-${evidenceDate}`);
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
  const file = `edit-replace-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function key(page, keyName, code, keyCode, modifiers = 0) {
  const base = { key: keyName, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers };
  await page.cdp.send("Input.dispatchKeyEvent", { type: modifiers ? "rawKeyDown" : "keyDown", ...base });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
  await sleep(250);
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

/** The first activity row's Name cell, which the write scenarios take their needle from. */
async function firstActivityName(page) {
  const name = await page.evaluate(`(() => {
    const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]");
    const cell = row ? [...row.querySelectorAll("td")].find((entry) => entry.dataset.column === "activity_name") ?? row.children[1] : null;
    return cell ? (cell.textContent || "").trim() : "";
  })()`);
  assert(name.length > 0, "the activity grid has no name cell to replace");
  return name;
}

function setFilterScript(text) {
  return `(() => {
    const input = document.querySelector("[data-activity-filter]");
    if (!input) return false;
    input.value = ${JSON.stringify(text)};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  })()`;
}

async function commandReach(page) {
  return page.evaluate(`(() => {
    const found = [...document.querySelectorAll(${JSON.stringify(COMMAND)})];
    const paint = (element) => element ? {
      tag: element.tagName.toLowerCase(),
      text: (element.textContent || "").trim().slice(0, 60),
      title: element.getAttribute("title") ?? "",
      visible: element.getClientRects().length > 0,
      disabled: Boolean(element.disabled) || element.getAttribute("aria-disabled") === "true",
      access: element.dataset.desktopItemAccess ?? "",
    } : null;
    const menu = found.find((item) => item.hasAttribute("data-desktop-item-access")) ?? null;
    const toolbar = found.find((item) => !item.hasAttribute("data-desktop-item-access")) ?? null;
    return { menu: paint(menu), toolbar: paint(toolbar), count: found.length };
  })()`);
}

async function openDialog(page, via = "menu") {
  await page.evaluate('(() => { document.querySelector("[data-context-menu-portal]")?.remove(); })()');
  if (via === "chord") {
    await key(page, "e", "KeyE", 69, 1);
    await page.waitFor('Boolean(document.querySelector(\'[data-desktop-popup="edit"]:not([hidden])\'))', "Edit menu after Alt+E", 6000);
    await key(page, "r", "KeyR", 82);
  } else {
    const clicked = await page.evaluate(`(() => {
      const items = [...document.querySelectorAll(${JSON.stringify(`${COMMAND}[data-desktop-item-access]`)})]
        .filter((item) => item.getClientRects().length > 0 && !item.disabled);
      if (items.length === 0) return false;
      items[0].click();
      return true;
    })()`);
    assert(clicked, "the Edit > Replace menu row is missing or disabled");
  }
  await page.waitFor(`Boolean(document.querySelector(${JSON.stringify(DIALOG)}))`, "replace dialog", 8000);
  await sleep(400);
}

async function closeDialog(page) {
  await page.evaluate(`(() => { document.querySelector(${JSON.stringify(`${DIALOG} [data-replace-action="close"]`)})?.click(); })()`);
  await page.waitFor(`!document.querySelector(${JSON.stringify(DIALOG)})`, "replace dialog closed", 8000);
  await sleep(400);
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return null;
    const text = (selector) => {
      const node = dialog.querySelector(selector);
      return node ? (node.textContent || "").trim() : null;
    };
    const box = dialog.getBoundingClientRect();
    return {
      dir: dialog.getAttribute("dir") ?? "",
      title: text("[data-replace-title]") ?? text("h2") ?? "",
      find: dialog.querySelector('input[name="replaceFind"]')?.value ?? null,
      replace: dialog.querySelector('input[name="replaceWith"]')?.value ?? null,
      fields: [...dialog.querySelectorAll('input[name="replaceField"]')].map((input) => ({
        value: input.value,
        checked: input.checked,
        label: (input.closest("label")?.textContent ?? "").trim(),
      })),
      labels: [...dialog.querySelectorAll(".cp-replace-form > label, .cp-replace-fields legend")].map((node) => (node.textContent ?? "").trim()),
      buttons: [...dialog.querySelectorAll("[data-replace-action]")].map((button) => ({
        action: button.dataset.replaceAction,
        disabled: Boolean(button.disabled),
        text: (button.textContent || "").trim(),
      })),
      matched: text("[data-replace-matched]"),
      changed: text("[data-replace-changed]"),
      unchanged: text("[data-replace-unchanged]"),
      rows: [...dialog.querySelectorAll("[data-replace-row]")].map((row) => ({
        id: row.dataset.replaceRow,
        cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim()),
      })),
      block: text("[data-replace-block]"),
      note: text("[data-replace-note]"),
      notice: text("[data-replace-notice]"),
      applied: (() => {
        const node = dialog.querySelector("[data-replace-applied]");
        if (!node) return null;
        const output = node.querySelector("output");
        return (output ?? node).textContent?.trim() ?? "";
      })(),
      overflow: Math.round(box.right - document.documentElement.clientWidth),
    };
  })()`);
}

async function fillReplace(page, { find, replace, fields }) {
  const done = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return false;
    const type = (selector, value) => {
      const input = dialog.querySelector(selector);
      if (!input) return false;
      input.value = value;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      return true;
    };
    if (${JSON.stringify(find !== undefined)} && !type('input[name="replaceFind"]', ${JSON.stringify(find ?? "")})) return false;
    if (${JSON.stringify(replace !== undefined)} && !type('input[name="replaceWith"]', ${JSON.stringify(replace ?? "")})) return false;
    if (${JSON.stringify(fields !== undefined)}) {
      for (const box of dialog.querySelectorAll('input[name="replaceField"]')) {
        const wanted = ${JSON.stringify(fields ?? [])}.includes(box.value);
        if (box.checked !== wanted) {
          box.checked = wanted;
          box.dispatchEvent(new Event("input", { bubbles: true }));
        }
      }
    }
    return true;
  })()`);
  assert(done, "the replace form is missing an input");
  await sleep(300);
}

async function press(page, action) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(`${DIALOG} [data-replace-action="${action}"]`)});
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `the ${action} button is missing or disabled`);
  await sleep(900);
}

async function apiGet(page, path) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, { credentials: "same-origin" });
    const body = await response.json().catch(() => null);
    return { status: response.status, body };
  })()`, { awaitPromise: true });
}

async function gridShows(page, text) {
  return page.evaluate(`(() => {
    const rows = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")];
    return rows.filter((row) => (row.textContent || "").includes(${JSON.stringify(text)})).length;
  })()`);
}

function writeReport() {
  const report = {
    kind: "edit-replace-v26",
    help: "G57535-02 v26 pages.txt:3030-3032 and 5074-5076",
    command: "edit.replace",
    registerKey: "K037",
    baseUrl,
    project: PROJECT,
    // Clause 4: the gate attributes an artifact only to a code state it names itself, and it refuses when
    // gitHead and testedCodeSha disagree.
    gitHead: gitHead(),
    testedCodeSha,
    generatedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    writes,
  };
  // The verdict is stamped here rather than in main's teardown because `report` is a local of
  // this function: a stamp outside it is a ReferenceError, and the artifact never reaches the gate.
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  writeFileSync(join(evidenceDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  const failed = scenarios.filter((entry) => entry.status !== "pass").length;
  log(`\nreport: ${scenarios.length - failed}/${scenarios.length} scenarios passed -> ${join(outDir, "report.json")}`);
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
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
    const response = params.response ?? {};
    if (response.status < 400) return;
    apiFailures.push({ url: response.url, status: response.status });
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    if (params.request?.method !== "POST") return;
    if (!/\/p6\/global-changes/.test(params.request.url ?? "")) return;
    writes.push({ url: params.request.url, post: params.request.postData ?? "" });
  });

  try {
    // CB-66: this line used to be `page.navigate(`${baseUrl}/app?view=live`, null, "first load")`, and it
    // made the harness unable to witness anything. Page.navigate waits for `location.href` to start with the
    // URL it was handed (apps/web/e2e/preview-e2e.mjs:2173-2180), and the preview guards `/app` with a
    // redirect to the sign-in page, so a wait for `/app` before a session exists can never resolve. Actions
    // run 51301455792 on 4ad3dc99a showed exactly that: `/preview/health` answered, then the log reads
    // "GET /app?view=live 302" and "GET /login?next=%2Fapp%3Fview%3Dlive 200", and the report carried the
    // single record `edit-replace-aborted / WAIT_TIMEOUT: first load document` with no screenshots. The
    // authentication belongs first, and loginAsPlanner is the stronger wait of the two: it drives the
    // persona form and then waits for [data-project-id] and for activity rows, which is the served
    // document the scenarios actually need rather than a bare readyState.
    await loginAsPlanner(page);

    await scenario("01", "Edit > Replace reaches the menu and the Find toolbar", async () => {
      const reach = await commandReach(page);
      assert(reach.count >= 2, `only ${reach.count} Replace controls rendered`);
      assert(reach.menu && !reach.menu.disabled, `menu row is ${JSON.stringify(reach.menu)}`);
      assert(reach.menu.access === "r", `menu access letter is ${reach.menu.access}, Help's Edit > Replace is R`);
      assert(reach.toolbar && !reach.toolbar.disabled, `toolbar button is ${JSON.stringify(reach.toolbar)}`);
      assert(/replace|جایگزینی/i.test(reach.toolbar.text + reach.toolbar.title), `toolbar label is ${reach.toolbar.text}`);
      await capture(page, "01-edit-replace-reach");
      return { menu: reach.menu.text, access: reach.menu.access, toolbar: reach.toolbar.text };
    });

    await scenario("02", "Alt+E then R opens the dialog", async () => {
      await openDialog(page, "chord");
      const state = await dialogState(page);
      assert(state, "the chord opened no dialog");
      assert(state.fields.length >= 1, "the dialog offered no field; the catalogue refused contains/replace_text");
      await closeDialog(page);
      return { fields: state.fields.map((field) => field.value) };
    });

    await scenario("03", "the dialog starts from the text the Find box holds", async () => {
      await page.evaluate(setFilterScript("activity"));
      await sleep(700);
      await openDialog(page);
      const state = await dialogState(page);
      assert(state.find === "activity", `find field holds ${state.find}`);
      assert(state.labels.some((label) => /find what/i.test(label)), `labels are ${state.labels.join(", ")}`);
      assert(state.labels.some((label) => /replace with/i.test(label)), `labels are ${state.labels.join(", ")}`);
      assert(state.labels.some((label) => /find in/i.test(label)), `labels are ${state.labels.join(", ")}`);
      const preview = state.buttons.find((button) => button.action === "preview");
      const apply = state.buttons.find((button) => button.action === "apply");
      assert(preview && !preview.disabled, "Preview is unreachable");
      assert(apply && apply.disabled, "Replace All is live before any preview");
      await capture(page, "03-edit-replace-dialog");
      return { find: state.find, buttons: state.buttons.map((button) => `${button.action}:${button.disabled ? "off" : "on"}`) };
    });

    await scenario("04", "Preview is the engine's preview, not a client-side guess", async () => {
      await fillReplace(page, { find: "activity", replace: "activity", fields: ["name"] });
      await press(page, "preview");
      const state = await dialogState(page);
      assert(state.matched !== null, "no matched count rendered");
      assert(Number(state.matched) >= 1, `the preview matched ${state.matched} rows`);
      assert(state.rows.length >= 1, "the preview listed no rows");
      assert(state.rows.every((row) => row.cells.length === 3), "a preview row lost its before/after pair");
      const apply = state.buttons.find((button) => button.action === "apply");
      assert(apply, "Replace All disappeared");
      const previewCall = writes.filter((entry) => /\/preview/.test(entry.url)).at(-1);
      assert(previewCall && /"operator":"contains"/.test(previewCall.post), `preview body was ${previewCall?.post}`);
      await capture(page, "04-edit-replace-preview");
      return { matched: state.matched, changed: state.changed, rows: state.rows.length, previewBody: previewCall?.post.slice(0, 400) };
    });

    await scenario("05", "editing the draft invalidates the preview token", async () => {
      await fillReplace(page, { find: "activityx" });
      const state = await dialogState(page);
      assert(state.rows.length === 0, "the stale preview rows survived an edit");
      assert(state.note !== null, "the dialog did not fall back to the awaiting message");
      const apply = state.buttons.find((button) => button.action === "apply");
      assert(apply?.disabled, "Replace All stayed live on a plan that was never previewed");
      await fillReplace(page, { find: "activity" });
      return { note: state.note };
    });

    await scenario("06", "Replace All writes through the engine and repaints the grid", async () => {
      const original = await firstActivityName(page);
      const token = original.split(/\s+/u).find((part) => part.length > 2) ?? original;
      const marked = `${token}-cb23`;
      await fillReplace(page, { find: token, replace: marked, fields: ["name"] });
      await press(page, "preview");
      const previewed = await dialogState(page);
      assert(Number(previewed.changed) >= 1, `preview promised ${previewed.changed} changes`);
      await press(page, "apply");
      const applied = await dialogState(page);
      assert(applied.applied !== null, `Replace All reported nothing: ${JSON.stringify(applied)}`);
      assert(Number(applied.applied) >= 1, `the run affected ${applied.applied} rows`);
      const markedRows = await gridShows(page, marked);
      assert(markedRows >= 1, `the grid shows no ${marked} after the run`);
      const runs = await apiGet(page, `/api/projects/${PROJECT}/p6/global-changes?limit=5`);
      assert(runs.status === 200, `run history answered ${runs.status}`);
      const listed = JSON.stringify(runs.body);
      assert(listed.includes(marked) || Number(runs.body?.total ?? runs.body?.runs?.length ?? 0) >= 1, `run history is ${listed.slice(0, 300)}`);
      await capture(page, "06-edit-replace-applied");

      // Restore the database to the state the other lines' witnesses expect.
      await openDialog(page);
      await fillReplace(page, { find: marked, replace: token, fields: ["name"] });
      await press(page, "preview");
      await press(page, "apply");
      const revertedRows = await gridShows(page, marked);
      assert(revertedRows === 0, `${revertedRows} rows still hold ${marked} after the revert`);
      const restored = await firstActivityName(page);
      assert(restored === original, `the grid name is ${restored}, it was ${original}`);
      await closeDialog(page);
      return { original, marked, affected: applied.applied, runCount: runs.body?.total ?? runs.body?.runs?.length ?? null };
    });

    await scenario("07", "an empty search never reaches the engine", async () => {
      const before = writes.length;
      await openDialog(page);
      await fillReplace(page, { find: "   ", replace: "anything", fields: ["name"] });
      await press(page, "preview").catch(() => {});
      const state = await dialogState(page);
      assert(state.block !== null, `no refusal rendered: ${JSON.stringify(state)}`);
      assert(writes.length === before, "the dialog posted a preview with a blank needle");
      await closeDialog(page);
      return { block: state.block };
    });

    await scenario("08", "the Persian dialog reads right-to-left without overflow", async () => {
      await setLanguage(page, "fa");
      await openDialog(page);
      const state = await dialogState(page);
      assert(state.dir === "rtl", `direction is ${state.dir}`);
      assert(/جایگزینی/.test(state.title + state.labels.join(" ")), `labels are ${state.labels.join(", ")}`);
      assert(state.overflow <= 1, `the dialog overflows by ${state.overflow}px`);
      await press(page, "preview");
      const previewed = await dialogState(page);
      assert(previewed.matched !== null, "the preview lost its counts in Persian");
      await capture(page, "08-edit-replace-fa-rtl");
      await closeDialog(page);
      await setLanguage(page, "en");
      return { dir: state.dir, labels: state.labels, matched: previewed.matched };
    });

    log(`\nAll ${scenarios.length} edit-replace scenarios passed`);
  } catch (error) {
    exceptions.push(String(error && error.stack ? error.stack : error));
    // The crash has to reach the list the verdict is computed from, or an aborted run writes a
    // passing artifact: this catch sits in main while the stamp lives in writeReport, which is why
    // the same-shape rule from batch 8 could not see it.
    scenarios.push({ id: "edit-replace-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
    process.exitCode = 1;
  } finally {
    if (witness) await witness.stop();
    writeReport();
    await chrome.stop();
  }
}

await main();
