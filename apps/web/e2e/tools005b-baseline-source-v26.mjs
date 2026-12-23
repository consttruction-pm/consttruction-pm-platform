#!/usr/bin/env node
/**
 * TOOLS-005b witness — the Project Baseline field's second answer and the baseline half of the run
 * it feeds (Help v26 ch. 11 printed p. 11 of 31, corpus register p. 434; the stored-values rule is
 * ch. 11 printed p. 10).
 *
 * What is claimed here is behaviour, not markup:
 *   S1 the Cost window's Baseline Assignments table starts unassigned, the PROJECT slot's Assign
 *      dialog offers Help's second answer, and a comparison role's dialog does not;
 *   S2 selecting "Current Project" writes the slot through the role-addressed route and the register
 *      reads back CURRENT_PROJECT with no snapshot, while the table names the choice instead of the
 *      "null — null" the field used to print;
 *   S3 Tools > Summarize states that same choice before any run, from the catalogue the route
 *      answers rather than from the click that set it;
 *   S4 a run taken with the live choice stores baseline rows whose source is the current project and
 *      no id, and says so in its own line and in the project's line;
 *   S5 the register's snapshot answer is reachable from the same dialog: the replace warning names
 *      the live slot, the captured baseline appears in the select, and choosing it re-writes the slot
 *      to BASELINE with that id;
 *   S6 a run taken with the stored baseline rolls from it, so the two choices leave two different
 *      registers behind — the same command, the source field selected;
 *   S7 the register refuses the live answer on a comparison role (the route's own code, not a client
 *      invention) and stores nothing, so the slot a document describes is the slot that exists;
 *   S8 the History dialog lists both writes and derives Assigned vs Reassigned from `previous_*`,
 *      because the payload states no verb;
 *   S9 the same three surfaces render in the page's Persian captions.
 *
 * Everything runs in real Chrome against the local full-stack preview over the real WSGI routes.
 * The snapshot S5 needs is captured through the documented POST /p6/baselines/capture that the Cost
 * window's own capture form posts to; no page fixture is injected and no API response is mocked.
 * Unless CUBI_PREVIEW_URL points at an already-running preview, the harness starts its own preview (through
 * `ensurePreview`, which is what lets the CI browser-witness leg boot one at all - HS-007)
 * process on a free port over a disposable SQLite file outside the repository, and records the path
 * /preview/health names so these writes cannot be confused with the shared preview or production.
 *
 * Usage:
 *   node e2e/tools005b-baseline-source-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4311 node e2e/tools005b-baseline-source-v26.mjs
 */

import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  launchChrome,
  waitForHttp,
  artifactsDir,
  gitHead,
} from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-17";
const outDir = join(artifactsDir, "tools005b-baseline-source-v26");
// HS-007: no default address. The browser-witness workflow starts no preview, so a hard-coded port here would boot
// Chrome against a closed socket; an empty target lets `ensurePreview` start a managed preview on a free port,
// and a developer who exports CUBI_PREVIEW_URL still attaches to their own server.
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `tools005b-baseline-source-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(join(evidenceDir, "published"), { recursive: true });
// A stale failure.png from an earlier attempt would read as a scenario that did not pass.
for (const stale of [join(outDir, "failure.png"), join(evidenceDir, "failure.png")]) {
  if (existsSync(stale)) rmSync(stale);
}

const PROJECT = "preview-rps-01";
const ASSIGN_CONTRACT = "p6-baseline-assignment-api.v1";
const CURRENT_VALUE = "__current_project__";
const stamp = Date.now().toString(36).toUpperCase();
const CAPTURED = `T5B-BL-${stamp}`;
const CURRENCY_CARRIER = `T5B-CUR-${stamp}`;

const assignDialog = 'dialog[data-baseline-dialog="assign"]';
const historyDialog = 'dialog[data-baseline-dialog="history"]';
const summarizeDialog = 'dialog[data-desktop-dialog="summarize"]';
const costRoot = "[data-cost-page]";
const summaryTable = `${costRoot} #cp-cost-baseline-summary table`;

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];
const notes = [];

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

/**
 * A marker that exists but was never painted proves nothing, so every assertion below first scrolls
 * the node into view and then demands a real box inside the viewport.
 */
async function painted(page, selector) {
  return page.evaluate(`(() => {
    const nodes = [...document.querySelectorAll(${JSON.stringify(selector)})];
    if (!nodes.length) return { count: 0, boxes: [] };
    nodes[0].scrollIntoView({ block: "center", inline: "nearest" });
    const boxes = nodes.map((node) => {
      const box = node.getBoundingClientRect();
      return {
        x: Math.round(box.x), y: Math.round(box.y),
        w: Math.round(box.width), h: Math.round(box.height),
        visible: box.width > 0 && box.height > 0 && box.bottom > 0 && box.top < window.innerHeight,
      };
    });
    return { count: nodes.length, boxes, viewport: { w: window.innerWidth, h: window.innerHeight } };
  })()`);
}

function assertPainted(state, label) {
  assert(state.count > 0, `${label}: no node matched`);
  assert(
    state.boxes.every((box) => box.visible),
    `${label}: a matched node was not painted ${JSON.stringify(state.boxes)} in ${JSON.stringify(state.viewport)}`,
  );
  return state.boxes[0];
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

async function capture(page, name) {
  const file = `tools005b-baseline-source-v26/${name}.png`;
  await page.screenshot(file);
  const source = join(artifactsDir, file);
  copyFileSync(source, join(evidenceDir, "published", `${name}.png`));
  const digest = createHash("md5").update(readFileSync(source)).digest("hex");
  screenshots.push(`${name}.png`);
  return { file, md5: digest };
}

async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json" },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
}

/** The register's own answer for the four slots, read over HTTP rather than remembered from a click. */
async function summaryRecord(page) {
  const result = await api(page, "GET", `/api/projects/${PROJECT}/p6/baselines/summary`);
  assert(result.status === 200, `baseline summary read answered ${result.status}`);
  assert(result.body?.kind === "p6_baseline_summary", `summary kind is ${JSON.stringify(result.body?.kind)}`);
  return result.body;
}

async function baselineDictionary(page) {
  const result = await api(page, "GET", `/api/projects/${PROJECT}/p6/baselines`);
  assert(result.status === 200, `baseline dictionary read answered ${result.status}`);
  const rows = result.body?.baselines ?? result.body?.items ?? [];
  // GET /p6/baselines nests the identity: each row is {contract_version, kind, scope, baseline}. The
  // ids are flattened here so the scenarios below read one shape; measured in gates/t005b-dictionary-probe.log.
  return Array.isArray(rows)
    ? rows.map((row) => ({ ...row, baseline_id: row?.baseline?.baseline_id ?? row?.baseline_id ?? null }))
    : [];
}

async function summarizeCatalogue(page) {
  const result = await api(page, "GET", `/api/projects/${PROJECT}/p6/summarize`);
  assert(result.status === 200, `summarize catalogue read answered ${result.status}`);
  return result.body;
}

async function openCost(page) {
  const mounted = await page.evaluate(`(() => {
    const host = document.querySelector(${JSON.stringify(costRoot)});
    return Boolean(host && host.querySelector(${JSON.stringify(summaryTable)}));
  })()`);
  if (!mounted) {
    const clicked = await page.evaluate(`(() => {
      const buttons = [...document.querySelectorAll('[data-menu="cost"]')];
      const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(clicked, "the Cost rail button is missing");
    await page.waitForSelector(`${summaryTable} tbody tr`, "baseline roles table", 20000);
  }
  // The table is settled when it stopped reading the register, not when it first appeared.
  await page.waitFor(
    `(() => {
      const host = document.querySelector(${JSON.stringify(costRoot)});
      const panel = host?.querySelector("#cp-cost-baseline-summary");
      if (!panel) return false;
      const text = panel.textContent ?? "";
      return !text.includes("Loading baseline assignments") && !text.includes("could not be read");
    })()`,
    "baseline assignments settled",
    20000,
  );
  await sleep(400);
}

/** Every row of the roles table as the operator reads it. */
async function costRolesRows(page) {
  return page.evaluate(`(() => {
    const table = document.querySelector(${JSON.stringify(summaryTable)});
    if (!table) return [];
    return [...table.querySelectorAll("tbody tr")].map((row) => ({
      role: (row.querySelector("strong")?.textContent ?? "").trim(),
      cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent ?? "").trim()),
    }));
  })()`);
}

async function closeAssignDialog(page) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const open = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(assignDialog)});
      return Boolean(dialog && dialog.open);
    })()`);
    if (!open) return true;
    await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(assignDialog)});
      if (!dialog) return;
      const cancel = dialog.querySelector("[data-baseline-assign-action=\\"cancel\\"]");
      if (cancel) cancel.click();
      else dialog.close();
    })()`);
    await sleep(200);
  }
  return false;
}

async function openAssignDialog(page, role) {
  await closeAssignDialog(page);
  await page.click(`${costRoot} [data-baseline-dialog-action="open-assign"][data-role="${role}"]`);
  await page.waitForSelector(`${assignDialog}[open]`, `assign dialog for ${role}`, 20000);
  await page.waitFor(
    `!document.querySelector(${JSON.stringify(assignDialog)})?.querySelector("[data-baseline-assign-select]")?.disabled`,
    `${role} assign select enabled`,
  );
  await sleep(300);
}

async function assignDialogView(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(assignDialog)});
    if (!dialog || !dialog.open) return { open: false };
    const text = (node) => (node?.textContent ?? "").trim();
    const select = dialog.querySelector("[data-baseline-assign-select]");
    return {
      open: true,
      heading: text(dialog.querySelector("h2")),
      fieldLabel: text(dialog.querySelector(".cp-baseline-field span")),
      warning: text(dialog.querySelector(".cp-baseline-warning")) || null,
      error: text(dialog.querySelector(".cp-baseline-error")) || null,
      success: text(dialog.querySelector(".cp-baseline-success")) || null,
      options: [...(select?.querySelectorAll("option") ?? [])].map((option) => ({
        value: option.value,
        label: (option.textContent ?? "").trim(),
      })),
      selected: select?.value ?? null,
      assignDisabled: Boolean(dialog.querySelector("[data-baseline-assign-action=\\"assign\\"]")?.disabled),
    };
  })()`);
}

/** Sets the select the way the operator does: a real value change, then the dialog's own Assign. */
async function chooseAndAssign(page, value) {
  const changed = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(assignDialog)});
    const select = dialog?.querySelector("[data-baseline-assign-select]");
    if (!select) return "missing";
    select.value = ${JSON.stringify(value)};
    if (select.value !== ${JSON.stringify(value)}) return "refused";
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return "changed";
  })()`);
  assert(changed === "changed", `the assign select would not take ${value}: ${changed}`);
  await page.waitFor(
    `(() => {
      const dialog = document.querySelector(${JSON.stringify(assignDialog)});
      const assign = dialog?.querySelector("[data-baseline-assign-action=\\"assign\\"]");
      return Boolean(assign) && !assign.disabled && !dialog.querySelector("[data-baseline-assign-action=\\"cancel\\"]")?.disabled;
    })()`,
    "Assign became clickable",
  );
  await sleep(200);
  await page.click(`${assignDialog} [data-baseline-assign-action="assign"]`);
  await page.waitFor(
    `(() => {
      const dialog = document.querySelector(${JSON.stringify(assignDialog)});
      return Boolean(dialog?.querySelector(".cp-baseline-success") || dialog?.querySelector(".cp-baseline-error"));
    })()`,
    "the assign dialog answered",
    30000,
  );
  const view = await assignDialogView(page);
  assert(!view.error, `the assign failed: ${view.error}`);
  // The success state hands the operator a Close button; dismissing it is part of the flow.
  await page.click(`${assignDialog} form[method="dialog"] button[type="submit"]`);
  await page.waitFor(`!document.querySelector(${JSON.stringify(assignDialog)})?.open`, "assign dialog closed");
  await sleep(400);
  return view;
}

/** Raises Tools > Summarize the way the shell does: Alt+T, then the row's own letter Z. */
async function openSummarize(page) {
  await closeSummarize(page);
  const focused = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"]');
    if (!trigger) return "no menubar trigger";
    trigger.focus();
    return document.activeElement === trigger ? "menubar trigger" : "focus refused";
  })()`);
  assert(focused === "menubar trigger", `could not focus the shell for the chord: ${focused}`);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "t", code: "KeyT", windowsVirtualKeyCode: 84, nativeVirtualKeyCode: 84, modifiers: 1 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "t", code: "KeyT", windowsVirtualKeyCode: 84, nativeVirtualKeyCode: 84, modifiers: 1 });
  await sleep(300);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "z", code: "KeyZ", windowsVirtualKeyCode: 90, nativeVirtualKeyCode: 90 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "z", code: "KeyZ", windowsVirtualKeyCode: 90, nativeVirtualKeyCode: 90 });
  await page.waitForSelector(`${summarizeDialog}[open]`, "summarize dialog raised by Alt-T, Z", 20000);
  return waitSettled(page);
}

async function closeSummarize(page) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const open = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(summarizeDialog)});
      return Boolean(dialog && dialog.open);
    })()`);
    if (!open) return true;
    await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(summarizeDialog)});
      if (!dialog) return;
      const cancel = dialog.querySelector("[data-dialog-cancel]");
      if (cancel) cancel.click();
      else dialog.close();
    })()`);
    await sleep(200);
  }
  return false;
}

async function summarizeView(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(summarizeDialog)});
    if (!dialog || !dialog.open) return { open: false };
    const text = (node) => (node?.textContent ?? "").trim();
    return {
      open: true,
      hasBaselineFieldset: Boolean(dialog.querySelector("[data-summarize-baseline]")),
      baselineState: text(dialog.querySelector("[data-summarize-baseline-state]")) || null,
      baselineEmpty: text(dialog.querySelector("[data-summarize-baseline-empty]")) || null,
      baselineRows: [...dialog.querySelectorAll("[data-summarize-baseline-row]")].map((row) =>
        [...row.querySelectorAll("td")].map((cell) => text(cell))),
      busy: Boolean(dialog.querySelector("[data-summarize-busy]")),
      runDisabled: Boolean(dialog.querySelector("[data-summarize-run]")?.disabled),
      reloadDisabled: Boolean(dialog.querySelector("[data-summarize-reload]")?.disabled),
      hasResult: Boolean(dialog.querySelector("[data-summarize-result]")),
      baselineRunLine: text(dialog.querySelector("[data-summarize-baseline-run]")) || null,
      outcomes: [...dialog.querySelectorAll("[data-summarize-baseline-outcome]")].map((node) => ({
        project: node.dataset.summarizeBaselineOutcome,
        text: text(node),
        notes: [...node.querySelectorAll("[data-summarize-baseline-note]")].map((span) => text(span)),
      })),
    };
  })()`);
}

/** The dialog is settled when its catalogue read finished: no busy note and Run clickable again. */
async function waitSettled(page, timeoutMs = 45000) {
  const deadline = Date.now() + timeoutMs;
  let last = await summarizeView(page);
  while (Date.now() < deadline) {
    if (last.open && !last.busy && !last.runDisabled && !last.reloadDisabled) return last;
    await sleep(300);
    last = await summarizeView(page);
  }
  assert(last.open, "the Summarize dialog never opened");
  assert(!last.busy, "the dialog stayed busy: its catalogue read never finished");
  assert(!last.runDisabled, "Run stayed disabled: the catalogue never became runnable");
  return last;
}

/** Waits until the dialog reports a finished run (a result block, or a run error). */
async function waitRun(page, timeoutMs = 90000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const state = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(summarizeDialog)});
      if (!dialog) return { gone: true };
      const text = (node) => (node?.textContent ?? "").trim();
      return {
        busy: Boolean(dialog.querySelector("[data-summarize-busy]")),
        hasResult: Boolean(dialog.querySelector("[data-summarize-result]")),
        error: text(dialog.querySelector("[data-summarize-run-error]")) || null,
      };
    })()`);
    if (state.hasResult || state.error) return state;
    if (state.busy) {
      await sleep(300);
      continue;
    }
    const stillWorking = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(summarizeDialog)});
      return Boolean(dialog?.querySelector('[data-summarize-run][disabled]'));
    })()`);
    if (stillWorking) {
      await sleep(300);
      continue;
    }
    return state;
  }
  throw new Error("WAIT_TIMEOUT: the summarize run never reported a result");
}

async function runSummarize(page) {
  await sleep(400);
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(`${summarizeDialog} [data-summarize-run]`)});
    if (!button) return "missing";
    if (button.disabled) return "disabled";
    button.click();
    return "clicked";
  })()`);
  assert(clicked === "clicked", `submit run: ${clicked}`);
  const settled = await waitRun(page);
  assert(!settled.error, `the run reported an error: ${settled.error}`);
  await sleep(400);
  return summarizeView(page);
}

async function openHistoryDialog(page, role) {
  await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(historyDialog)});
    if (dialog?.open) dialog.querySelector("form[method=\\"dialog\\"] button[type=\\"submit\\"]")?.click() ?? dialog.close();
  })()`);
  await sleep(250);
  await page.click(`${costRoot} [data-baseline-dialog-action="open-history"][data-role="${role}"]`);
  await page.waitForSelector(`${historyDialog}[open]`, `history dialog for ${role}`, 20000);
  await page.waitFor(
    `(() => {
      const dialog = document.querySelector(${JSON.stringify(historyDialog)});
      return Boolean(dialog) && !dialog.querySelector(".cp-baseline-loading");
    })()`,
    "history rows loaded",
    30000,
  );
  await sleep(300);
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(historyDialog)});
    const text = (node) => (node?.textContent ?? "").trim();
    return {
      heading: text(dialog.querySelector("h2")),
      error: text(dialog.querySelector(".cp-baseline-error")) || null,
      empty: text(dialog.querySelector(".cp-baseline-empty")) || null,
      headers: [...dialog.querySelectorAll("thead th")].map((cell) => text(cell)),
      rows: [...dialog.querySelectorAll("tbody tr")].map((row) =>
        [...row.querySelectorAll("td")].map((cell) => text(cell))),
    };
  })()`);
}

async function loginAs(page, baseUrl, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate(`(async () => { await fetch("/preview/logout", { method: "POST", redirect: "manual" }); })()`, { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection", 30000);
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(1200);
  await setLanguage(page, "en");
}

function pngDigests() {
  const dir = join(artifactsDir, "tools005b-baseline-source-v26");
  if (!existsSync(dir)) return [];
  // The list is ordered so two runs can be compared entry for entry, and each digest is over the
  // bytes on disk: two identical PNGs across different DOM states mean a capture that never painted.
  return readdirSync(dir)
    .filter((name) => name.endsWith(".png"))
    .sort()
    .map((name) => {
      const bytes = readFileSync(join(dir, name));
      return { file: name, md5: createHash("md5").update(bytes).digest("hex"), bytes: bytes.length };
    });
}

/**
 * Captures a snapshot through the Cost window's own form — the documented POST /p6/baselines/capture
 * the page submits — so the dictionary the assign select lists is the one this page re-read after
 * the write, not a fixture.
 */
async function captureBaselineThroughForm(page, baselineId, name, currency = "USD") {
  const raised = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(`${costRoot} [data-cost-capture-action="new"]`)});
    if (!button || button.disabled) return "unavailable";
    button.scrollIntoView({ block: "center", inline: "nearest" });
    button.click();
    return "clicked";
  })()`);
  assert(raised === "clicked", `the Capture baseline control is not usable: ${raised}`);
  await page.waitForSelector(`${costRoot} [data-cost-capture-form]`, "capture form", 20000);
  const filled = await page.evaluate(`(() => {
    const form = document.querySelector(${JSON.stringify(`${costRoot} [data-cost-capture-form]`)});
    if (!form) return "missing";
    form.querySelector('[name="capture-baseline-id"]').value = ${JSON.stringify(baselineId)};
    form.querySelector('[name="capture-name"]').value = ${JSON.stringify(name)};
    const type = form.querySelector('[name="capture-type"]');
    type.value = "USER_SELECTED";
    if (type.value !== "USER_SELECTED") return "type refused";
    // The Currency box arrives empty: it only carries a placeholder, and this project's current cost
    // rollup determines no currency, so the route refuses a capture without one
    // (BASELINE_CAPTURE_CURRENCY_REQUIRED, measured here and in
    // tests/test_summarize_preview_live_source.py). Naming it is ch. 6's own step.
    const currencyBox = form.querySelector('[name="capture-currency"]');
    if (!currencyBox) return "currency field missing";
    currencyBox.value = ${JSON.stringify(currency)};
    if (currencyBox.value !== ${JSON.stringify(currency)}) return "currency refused";
    return "filled";
  })()`);
  assert(filled === "filled", `the capture form would not take the draft: ${filled}`);
  await page.waitFor(
    `(() => {
      const form = document.querySelector(${JSON.stringify(`${costRoot} [data-cost-capture-form]`)});
      const submit = form?.querySelector('button[type="submit"]');
      return Boolean(submit) && !submit.disabled;
    })()`,
    "capture submit enabled",
  );
  await page.evaluate(`(() => {
    document.querySelector(${JSON.stringify(`${costRoot} [data-cost-capture-form]`)}).requestSubmit();
  })()`);
  await page.waitFor(
    `(() => {
      const notice = document.querySelector(${JSON.stringify(`${costRoot} [data-cost-notice]`)});
      return notice?.dataset.state === "ok" || notice?.dataset.state === "error";
    })()`,
    "capture notice",
    40000,
  );
  const notice = await page.evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(`${costRoot} [data-cost-notice]`)});
    return { state: node?.dataset.state ?? null, text: (node?.textContent ?? "").trim() };
  })()`);
  assert(notice.state === "ok", `the capture reported ${JSON.stringify(notice)}`);
  const dictionary = await baselineDictionary(page);
  const row = dictionary.find((item) => item.baseline_id === baselineId) ?? null;
  assert(row, `the register omits ${baselineId}: ${JSON.stringify(dictionary.map((item) => item.baseline_id))}`);
  return { notice: notice.text, dictionary_row: row };
}

async function main() {
  // HS-007: the shared boot, so a dispatch with no CUBI_PREVIEW_URL gets a preview instead of a Chrome pointed at a
  // closed port. `witness.runtime` is non-null only on that boot path, which is what the isolation note below reads.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);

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
    if (url.includes("/api/") && params.response.status >= 500) {
      apiFailures.push({ status: params.response.status, url });
    }
  });

  const report = {
    contract: "cubi-tools005b-baseline-source.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA || gitHead(),
    capturedAt: new Date().toISOString(),
    project: PROJECT,
    capturedBaselineId: CAPTURED,
    health,
    isolation: {
      database: health.database,
      production: health.production,
      demo_data: health.demo_data,
      read_only: health.read_only,
      mode: health.mode,
      note: witness.runtime
        ? "the harness started this preview itself: a disposable SQLite file in the system temp directory, its path recorded from /preview/health; the shared .preview database and production are never opened"
        : "CUBI_PREVIEW_URL was supplied, so the report records the database /preview/health names for this run",
    },
    scenarios,
    screenshots,
    notes,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Network.enable", {});
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, baseUrl, "Project administrator");

    const before = await summaryRecord(page);
    report.summaryBefore = before.roles;
    report.projectRevision = before.scope?.project_revision ?? null;
    log(`stored PROJECT slot ${JSON.stringify(before.roles?.PROJECT ?? null)} revision=${before.scope?.project_revision}`);

    await openCost(page);

    await scenario("S1", "the Cost window starts unassigned and only the PROJECT slot offers the current project", async () => {
      const rows = await costRolesRows(page);
      assert(rows.length === 4, `the roles table has ${rows.length} rows, not four`);
      assert(
        rows.every((row) => row.cells.join(" ").includes("Not assigned")),
        `a slot is already assigned: ${JSON.stringify(rows.map((row) => row.cells))}`,
      );
      const boxes = { table: assertPainted(await painted(page, summaryTable), "baseline roles table") };

      await openAssignDialog(page, "PROJECT");
      const projectView = await assignDialogView(page);
      assert(projectView.open, "the PROJECT assign dialog did not stay open");
      assert(
        projectView.fieldLabel === "Select baseline, or the current project",
        `PROJECT field label is "${projectView.fieldLabel}"`,
      );
      assert(
        projectView.options.some((option) => option.value === CURRENT_VALUE && option.label === "Current Project"),
        `PROJECT select lacks the current-project choice: ${JSON.stringify(projectView.options)}`,
      );
      assert(projectView.assignDisabled, "Assign is clickable with nothing selected");
      await capture(page, "S1-project-dialog-offers-current-project");
      await closeAssignDialog(page);

      await openAssignDialog(page, "PRIMARY");
      const primaryView = await assignDialogView(page);
      assert(
        !primaryView.options.some((option) => option.value === CURRENT_VALUE),
        `PRIMARY offers the live choice, which BASELINE_CURRENT_SOURCE_ROLES forbids: ${JSON.stringify(primaryView.options)}`,
      );
      assert(
        primaryView.fieldLabel === "Select baseline",
        `PRIMARY field label is "${primaryView.fieldLabel}"`,
      );
      const primaryBoxes = assertPainted(
        await painted(page, `${assignDialog} [data-baseline-assign-select]`),
        "PRIMARY assign select",
      );
      await capture(page, "S1-comparison-dialog-has-no-live-choice");
      await closeAssignDialog(page);
      return { rows: rows.map((row) => row.cells), project_options: projectView.options, primary_options: primaryView.options, boxes, primaryBoxes };
    });

    await scenario("S2", "choosing the current project writes the slot and the table names it instead of null", async () => {
      await openAssignDialog(page, "PROJECT");
      const firstTime = await assignDialogView(page);
      assert(!firstTime.warning, `an unassigned slot warned about replacing: ${firstTime.warning}`);
      const view = await chooseAndAssign(page, CURRENT_VALUE);
      const after = await summaryRecord(page);
      const slot = after.roles?.PROJECT ?? null;
      assert(slot, `the register still answers no PROJECT slot: ${JSON.stringify(after.roles)}`);
      assert(slot.source_kind === "CURRENT_PROJECT", `slot source_kind is ${slot.source_kind}`);
      assert(slot.baseline_id === null, `a live slot stored a snapshot id: ${JSON.stringify(slot.baseline_id)}`);
      assert(typeof slot.assigned_at === "string" && slot.assigned_at.length > 0, "the slot stored no assigned_at");
      report.liveAssignment = slot;

      const rows = await costRolesRows(page);
      const projectRow = rows.find((row) => row.role === "Project Baseline");
      assert(projectRow, `no Project Baseline row after the assign: ${JSON.stringify(rows.map((row) => row.role))}`);
      const printed = projectRow.cells.join(" | ");
      assert(/Current Project/.test(printed), `the row does not name the choice: "${printed}"`);
      assert(!/null/.test(printed), `the row prints a raw null: "${printed}"`);
      await capture(page, "S2-live-slot-named-in-the-table");
      return {
        slot,
        printed,
        success_notice: view.success,
        dictionary_count: (await baselineDictionary(page)).length,
      };
    });

    await scenario("S3", "Tools > Summarize states the live choice before any run", async () => {
      const view = await openSummarize(page);
      assert(view.hasBaselineFieldset, "the dialog renders no Project Baseline section");
      const expected = `Project Baseline: the current project — ${report.liveAssignment.assigned_at}.`;
      assert(view.baselineState === expected, `field sentence is "${view.baselineState}", expected "${expected}"`);
      const catalogue = await summarizeCatalogue(page);
      const block = catalogue.project_baseline ?? null;
      assert(block, `the catalogue answered no project_baseline block: ${JSON.stringify(Object.keys(catalogue))}`);
      assert(block.read === true, `catalogue reports the field unread: ${JSON.stringify(block)}`);
      assert(block.kind === "CURRENT_PROJECT", `catalogue kind is ${block.kind}`);
      assert(block.baseline_id === null, `catalogue names a snapshot for a live slot: ${JSON.stringify(block.baseline_id)}`);
      assertPainted(await painted(page, `${summarizeDialog} [data-summarize-baseline-state]`), "baseline field sentence");
      await capture(page, "S3-dialog-states-the-live-choice");
      return { field: view.baselineState, catalogue_block: block };
    });

    await scenario("S4", "the live choice rolls the project's current window once it carries a currency", async () => {
      // The seeded preview project is dated but unpriced: the capture route answers
      // BASELINE_CAPTURE_CURRENCY_REQUIRED for it, and P6BaselineCaptureService.current_baseline_rows
      // yields nothing while no currency is determinable. Storing a baseline through the Add button is
      // the product's own way to give the project a currency, so the live run then has a budget window
      // to roll. tests/test_summarize_preview_live_source.py pins the same two facts, including that an
      // unpriced project with no stored baseline honestly stores nothing.
      await closeSummarize(page);
      await openCost(page);
      await captureBaselineThroughForm(page, CURRENCY_CARRIER, "TOOLS-005b witness currency carrier");
      const afterCapture = await summaryRecord(page);
      assert(
        afterCapture?.roles?.PROJECT?.source_kind === "CURRENT_PROJECT",
        `the capture moved the live slot: ${JSON.stringify(afterCapture?.roles?.PROJECT)}`,
      );
      await openSummarize(page);
      const view = await runSummarize(page);
      const outcome = view.outcomes.find((row) => row.project === PROJECT);
      assert(outcome, `no baseline outcome line for ${PROJECT}: ${JSON.stringify(view.outcomes)}`);
      const stored = Number(/Baseline rows stored: (\d+)/.exec(outcome.text)?.[1] ?? NaN);
      assert(Number.isFinite(stored) && stored > 0, `the live source stored no baseline rows: "${outcome.text}"`);
      assert(
        outcome.text === `Baseline rows stored: ${stored}. Source: the current project.`,
        `outcome line is "${outcome.text}"`,
      );
      assert(
        view.baselineRunLine?.startsWith("Baseline rows stored:") && view.baselineRunLine.includes("Sources used: the current project."),
        `the run's own line is "${view.baselineRunLine}"`,
      );
      assertPainted(await painted(page, `${summarizeDialog} [data-summarize-baseline-run]`), "run baseline line");
      const afterRun = await summarizeCatalogue(page);
      const rollup = afterRun.baseline_rollup ?? [];
      assert(rollup.length > 0, "the register stored no baseline rollup rows for the live run");
      assert(
        // The register's own column names are source_kind and source_id, so this asserts on them
        // rather than on a baseline_id key the rollup rows never carry.
        rollup.every((row) => row.source_kind === "CURRENT_PROJECT" && !row.source_id),
        `a live run stored rows naming a snapshot: ${JSON.stringify(rollup.slice(0, 3))}`,
      );
      report.liveRun = { stored, rollup_rows: rollup.length };
      await capture(page, "S4-live-run-stores-rows-naming-the-current-project");
      return { outcome: outcome.text, run_line: view.baselineRunLine, rollup_rows: rollup.length, currency_carrier: CURRENCY_CARRIER };
    });

    await scenario("S5", "the same dialog can name a stored baseline, and the warning says what it replaces", async () => {
      await closeSummarize(page);
      await openCost(page);
      const captured = await captureBaselineThroughForm(page, CAPTURED, "TOOLS-005b witness snapshot");

      await openAssignDialog(page, "PROJECT");
      const occupied = await assignDialogView(page);
      assert(occupied.warning, "an occupied live slot raised no replace warning");
      assert(
        occupied.warning.includes("Current Project") && !/null/.test(occupied.warning),
        `the warning names neither the choice nor a clean value: "${occupied.warning}"`,
      );
      assert(
        occupied.options.some((option) => option.value === CURRENT_VALUE) &&
          occupied.options.some((option) => option.value === CAPTURED),
        `the select lost one of the two answers: ${JSON.stringify(occupied.options)}`,
      );
      const warningBox = assertPainted(await painted(page, `${assignDialog} .cp-baseline-warning`), "replace warning");
      await capture(page, "S5-warning-names-the-live-slot");
      await chooseAndAssign(page, CAPTURED);

      const after = await summaryRecord(page);
      const slot = after.roles?.PROJECT ?? null;
      assert(slot?.source_kind === "BASELINE", `slot source_kind after the snapshot assign is ${slot?.source_kind}`);
      assert(slot?.baseline_id === CAPTURED, `slot baseline_id is ${JSON.stringify(slot?.baseline_id)}`);
      // previous_* is not part of the summary slot payload: p6_baseline_assignment.py:704-718 lists
      // role/source_kind/baseline_id/name/baseline_type/source_revision/created_at/activity_count/
      // assigned_at/assigned_by and nothing else. The assignment row publishes it (same file,
      // to_payload at :129-138), and the history route serializes that payload
      // (p6_baseline_assignment_api.py:196), so "what did this write replace" is read from history,
      // where the rows come back ordered by history_sequence and the newest is last.
      const trail = await api(page, "GET", `/api/projects/${PROJECT}/p6/baselines/roles/PROJECT/history`);
      assert(trail.status === 200, `history read answered ${trail.status}`);
      const writes = trail.body?.history ?? [];
      const second = writes[writes.length - 1];
      assert(
        second?.source_kind === "BASELINE" && second?.baseline_id === CAPTURED,
        `the newest history row is not the snapshot write: ${JSON.stringify(second)}`,
      );
      assert(
        second?.previous_source_kind === "CURRENT_PROJECT",
        `the snapshot write recorded previous_source_kind ${JSON.stringify(second?.previous_source_kind)}`,
      );
      assert(
        second?.previous_baseline_id === null,
        `the live slot it replaced was recorded with a baseline id: ${JSON.stringify(second?.previous_baseline_id)}`,
      );
      report.snapshotAssignment = slot;
      report.snapshotWriteTrail = second;
      const rows = await costRolesRows(page);
      const projectRow = rows.find((row) => row.role === "Project Baseline");
      report.capturedDictionaryRow = captured.dictionary_row;
      return {
        capture_notice: captured.notice,
        warning: occupied.warning,
        warningBox,
        options: occupied.options,
        slot,
        snapshot_write: second,
        printed: projectRow?.cells.join(" | ") ?? null,
      };
    });

    await scenario("S6", "a run with the stored baseline rolls from it, so the two choices differ", async () => {
      await openSummarize(page);
      const stated = await waitSettled(page);
      const expected = `Project Baseline: the assigned baseline (${CAPTURED}) — ${report.snapshotAssignment.assigned_at}.`;
      assert(stated.baselineState === expected, `field sentence is "${stated.baselineState}", expected "${expected}"`);
      const view = await runSummarize(page);
      const outcome = view.outcomes.find((row) => row.project === PROJECT);
      assert(outcome, `no baseline outcome line for ${PROJECT}: ${JSON.stringify(view.outcomes)}`);
      const stored = Number(/Baseline rows stored: (\d+)/.exec(outcome.text)?.[1] ?? NaN);
      assert(Number.isFinite(stored), `outcome line states no count: "${outcome.text}"`);
      assert(
        outcome.text === `Baseline rows stored: ${stored}. Source: the assigned baseline (${CAPTURED}).`,
        `outcome line is "${outcome.text}"`,
      );
      const afterRun = await summarizeCatalogue(page);
      const rollup = afterRun.baseline_rollup ?? [];
      assert(rollup.length > 0, "the register stored no baseline rollup rows for the snapshot run");
      assert(
        rollup.every((row) => row.source_kind === "BASELINE" && row.source_id === CAPTURED),
        `the snapshot run stored rows naming another source: ${JSON.stringify(rollup.slice(0, 3))}`,
      );
      report.snapshotRun = { stored, rollup_rows: rollup.length };
      await capture(page, "S6-snapshot-run-names-its-baseline");
      await closeSummarize(page);
      return {
        outcome: outcome.text,
        run_line: view.baselineRunLine,
        rollup_rows: rollup.length,
        live_rollup_rows: report.liveRun?.rollup_rows ?? null,
      };
    });

    await scenario("S7", "the register refuses the live answer on a comparison role and stores nothing", async () => {
      const summaryBefore = await summaryRecord(page);
      const answer = await api(page, "POST", `/api/projects/${PROJECT}/p6/baselines/roles/PRIMARY/assign`, {
        contract_version: ASSIGN_CONTRACT,
        source_kind: "CURRENT_PROJECT",
        expected_revision: summaryBefore.scope?.project_revision ?? report.projectRevision,
        replace: false,
      });
      assert(answer.status >= 400 && answer.status < 500, `the refusal answered ${answer.status}`);
      const code = answer.body?.code ?? answer.body?.error?.code ?? null;
      assert(
        code === "BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED",
        `the refusal stated ${JSON.stringify(code)}: ${JSON.stringify(answer.body)}`,
      );
      const summaryAfter = await summaryRecord(page);
      assert(!summaryAfter.roles?.PRIMARY, `the refused call still wrote a slot: ${JSON.stringify(summaryAfter.roles?.PRIMARY)}`);
      assert(
        JSON.stringify(summaryAfter.roles?.PROJECT) === JSON.stringify(summaryBefore.roles?.PROJECT),
        "the refused call moved the PROJECT slot",
      );
      await openCost(page);
      const rows = await costRolesRows(page);
      const primaryRow = rows.find((row) => row.role === "Primary Baseline");
      await capture(page, "S7-comparison-role-refused");
      // `record` spreads the returned details over its own fields (line 101), so a key named `status`
      // would replace the scenario verdict: run 7 printed PASS S7 while the report stored status 400.
      return { refusal_status: answer.status, code, primary_row: primaryRow?.cells.join(" | ") ?? null };
    });

    await scenario("S8", "History lists both writes and derives the verb from previous_*", async () => {
      const history = await api(page, "GET", `/api/projects/${PROJECT}/p6/baselines/roles/PROJECT/history`);
      assert(history.status === 200, `history read answered ${history.status}`);
      const rows = history.body?.history ?? [];
      assert(rows.length >= 2, `the register holds ${rows.length} history rows after two writes`);
      assert(
        rows.every((row) => row.action === undefined || row.action === null),
        `the payload states an action, which the client would then not derive: ${JSON.stringify(rows.map((row) => row.action))}`,
      );
      const view = await openHistoryDialog(page, "PROJECT");
      assert(!view.error, `the history dialog reported ${view.error}`);
      assert(view.rows.length === rows.length, `the dialog lists ${view.rows.length} rows, the register answers ${rows.length}`);
      const liveRow = view.rows.find((row) => row[0] === "Current Project");
      const snapshotRow = view.rows.find((row) => row[0] === CAPTURED);
      assert(liveRow, `no history row names the live slot: ${JSON.stringify(view.rows)}`);
      assert(snapshotRow, `no history row names the captured baseline: ${JSON.stringify(view.rows)}`);
      assert(
        liveRow[1] === "Assigned" && liveRow[2] === "—",
        `the first write is not reported as a plain assign: ${JSON.stringify(liveRow)}`,
      );
      assert(
        snapshotRow[1] === "Reassigned" && snapshotRow[2] === "Current Project",
        `the second write does not derive its verb from previous_*: ${JSON.stringify(snapshotRow)}`,
      );
      assertPainted(await painted(page, `${historyDialog} tbody tr`), "history rows");
      await capture(page, "S8-history-derives-the-verb");
      await page.click(`${historyDialog} form[method="dialog"] button[type="submit"]`);
      await page.waitFor(`!document.querySelector(${JSON.stringify(historyDialog)})?.open`, "history dialog closed");
      return { payload_rows: rows.length, dialog_rows: view.rows.length, live_row: liveRow, snapshot_row: snapshotRow };
    });

    await scenario("S9", "the same three surfaces render in the page's Persian captions", async () => {
      await setLanguage(page, "fa");
      await openCost(page);
      await openAssignDialog(page, "PROJECT");
      const view = await assignDialogView(page);
      assert(
        view.options.some((option) => option.value === CURRENT_VALUE && option.label === "پروژهٔ فعلی"),
        `the Persian select omits «پروژهٔ فعلی»: ${JSON.stringify(view.options)}`,
      );
      assert(
        view.fieldLabel === "مبنا را انتخاب کنید، یا پروژهٔ فعلی را",
        `Persian field label is "${view.fieldLabel}"`,
      );
      const warningBox = assertPainted(await painted(page, `${assignDialog} .cp-baseline-warning`), "Persian replace warning");
      // The warning names the slot's current occupant, not the pending choice (apps/web/src/
      // baseline-dialogs.ts:142-148 builds the sentence from `assignment`), and by this point the
      // PROJECT slot holds the captured snapshot, so the Persian sentence must state that id.
      assert(
        /این جایگزین/.test(view.warning ?? "") && (view.warning ?? "").includes(CAPTURED),
        `the Persian warning does not name the snapshot the slot holds: "${view.warning}"`,
      );
      await capture(page, "S9-persian-warning-names-the-snapshot");
      await chooseAndAssign(page, CURRENT_VALUE);

      const liveSlot = (await summaryRecord(page)).roles?.PROJECT ?? null;
      assert(
        liveSlot?.source_kind === "CURRENT_PROJECT" && liveSlot?.baseline_id === null,
        `the Persian re-assign left the slot at ${JSON.stringify(liveSlot)}`,
      );
      await openAssignDialog(page, "PROJECT");
      const liveView = await assignDialogView(page);
      const liveWarningBox = assertPainted(
        await painted(page, `${assignDialog} .cp-baseline-warning`),
        "Persian live-slot replace warning",
      );
      // With the live choice in the slot, the same sentence ends in the register's own Persian name
      // for it (BASELINE_SOURCE_LABELS.CURRENT_PROJECT, baseline-dialogs.ts:144), pinned unit-side at
      // baseline-dialogs.test.ts:511.
      assert(
        (liveView.warning ?? "").endsWith("پروژهٔ فعلی"),
        `the Persian warning for a live slot is "${liveView.warning}"`,
      );
      await capture(page, "S9-persian-warning-names-the-live-slot");
      await closeAssignDialog(page);

      const faHistory = await openHistoryDialog(page, "PROJECT");
      assert(
        faHistory.rows.some((row) => row[1] === "جایگزینی مبنا") && faHistory.rows.some((row) => row[1] === "انتساب"),
        `Persian history verbs are missing: ${JSON.stringify(faHistory.rows)}`,
      );
      await page.click(`${historyDialog} form[method="dialog"] button[type="submit"]`);
      await page.waitFor(`!document.querySelector(${JSON.stringify(historyDialog)})?.open`, "Persian history dialog closed");

      const dialog = await openSummarize(page);
      // workspace-summarize.ts:655-661: a CURRENT_PROJECT field prints the label with no id in
      // parentheses, so the live slot's sentence is shorter than the snapshot one S6 checked.
      const expected = `مبنای پروژه: پروژهٔ فعلی — ${liveSlot.assigned_at}.`;
      assert(dialog.baselineState === expected, `Persian field sentence is "${dialog.baselineState}", expected "${expected}"`);
      const faBoxes = assertPainted(await painted(page, `${summarizeDialog} [data-summarize-baseline-state]`), "Persian baseline sentence");
      await capture(page, "S9-persian-summarize-baseline-field");
      await closeSummarize(page);
      await setLanguage(page, "en");
      return {
        warning: view.warning,
        warningBox,
        live_warning: liveView.warning,
        liveWarningBox,
        fa_history_rows: faHistory.rows,
        field: dialog.baselineState,
        faBoxes,
      };
    });

    report.finalSummary = (await summaryRecord(page)).roles;
    report.finalRollup = ((await summarizeCatalogue(page)).baseline_rollup ?? []).length;
    await closeSummarize(page);
    report.result = "pass";
  } catch (error) {
    report.result = "fail";
    report.fatal = String(error && error.stack ? error.stack : error);
    // HS-007: the crash joins the scenario list. The stamp computes the verdict from that list alone, so a run
    // that threw after every leg passed would otherwise serialise status=passed over a dead process.
    record("FATAL", "the run reaches its report step without throwing", "fail", { stack: report.fatal });
    try {
      await page.screenshot("tools005b-baseline-source-v26/failure.png");
      copyFileSync(
        join(artifactsDir, "tools005b-baseline-source-v26/failure.png"),
        join(evidenceDir, "published", "failure.png"),
      );
    } catch {
      notes.push("the failure screenshot could not be taken");
    }
    log(`\nFAILED: ${report.fatal}`);
  } finally {
    // The release comes before the verdict is written down, which is the order the shared guard asks for: a write
    // that throws between the two lines would leave the runner holding the port this run booted. The wording here
    // avoids naming the write call, because that guard reads this window on raw source.
    if (witness?.stop) await witness.stop();
    report.finishedAt = new Date().toISOString();
    report.pngDigests = pngDigests();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "witness-report.json"), JSON.stringify(report, null, 2));
    copyFileSync(join(outDir, "witness-report.json"), join(evidenceDir, "witness-report.json"));
    log(`\nwrote ${join(outDir, "witness-report.json")}`);
    log(`result=${report.result} database=${report.isolation.database} production=${report.isolation.production}`);
    // Each capture is listed with the digest of the bytes on disk, so two runs that produced the same
    // PNG for different DOM states are visible in the log instead of only inside the artifact.
    for (const png of report.pngDigests) log(`md5 ${png.md5} ${png.bytes} tools005b-baseline-source-v26/${png.file}`);
    await page.cdp.send("Browser.close").catch(() => {});
    log(`preview_released=${witness.runtime ? "booted by this run" : "attached to CUBI_PREVIEW_URL"}`);
  }
  const failed =
    report.result !== "pass" ||
    scenarios.some((row) => row.status !== "pass") ||
    exceptions.length > 0 ||
    consoleErrors.length > 0 ||
    apiFailures.length > 0;
  log(
    `scenarios=${scenarios.length} pass=${scenarios.filter((row) => row.status === "pass").length} ` +
      `exceptions=${exceptions.length} consoleErrors=${consoleErrors.length} apiFailures=${apiFailures.length}`,
  );
  log(`witness_exit=${failed ? 1 : 0}`);
  process.exit(failed ? 1 : 0);
}

main().catch((error) => {
  log(`FATAL ${String(error && error.stack ? error.stack : error)}`);
  log("witness_exit=1");
  process.exit(1);
});
