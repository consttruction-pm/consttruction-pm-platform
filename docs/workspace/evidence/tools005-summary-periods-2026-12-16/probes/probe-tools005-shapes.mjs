#!/usr/bin/env node
/**
 * Shape probe for the TOOLS-005 witness (throwaway, not evidence).
 *
 * The witness has to assert against the payload this deployment really answers with, not against
 * the fixture the unit tests invented. This probe logs into the disposable preview as Project
 * administrator, reads the stored summarization-period section, reads the Tools > Summarize
 * catalogue, runs one roll-up through the same route the dialog's Run button posts to, reads the
 * catalogue again and dumps every raw shape plus the dialog's own rendered markers to JSON.
 *
 * Usage (against an already-running preview):
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4291 node e2e/probe-tools005-shapes.mjs
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4291";
const outDir = join(artifactsDir, "probe-tools005");
mkdirSync(outDir, { recursive: true });
const PROJECT = "preview-rps-01";
const dialogSelector = 'dialog[data-desktop-dialog="summarize"]';
const dump = { baseUrl, project: PROJECT, steps: [] };

function log(message) {
  process.stdout.write(`${message}\n`);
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

async function setLanguage(page, locale) {
  await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = ${JSON.stringify(locale)};
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  await sleep(700);
}

async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  if (!clicked) throw new Error(`login button ${label} missing`);
  await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection", 30000);
  await page.click('[data-project-id="preview-rps-01"]');
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(1200);
  await setLanguage(page, "en");
}

async function main() {
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  dump.health = health;
  log(`health ${JSON.stringify({ status: health.status, database: health.database, production: health.production })}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

  await loginAs(page, "Project administrator");

  const prefs = await api(page, "GET", `/api/projects/${PROJECT}/administration/preferences`);
  dump.preferences_get = {
    status: prefs.status,
    keys: Object.keys(prefs.body ?? {}).sort(),
    summarize_periods: prefs.body?.summarize_periods ?? null,
    revision: prefs.body?.revision ?? prefs.body?.expected_revision ?? null,
  };
  log(`preferences GET ${prefs.status} summarize_periods=${JSON.stringify(prefs.body?.summarize_periods)}`);

  const before = await api(page, "GET", `/api/projects/${PROJECT}/p6/summarize`);
  dump.catalogue_before = {
    status: before.status,
    keys: Object.keys(before.body ?? {}).sort(),
    summarize_periods: before.body?.summarize_periods ?? null,
    spreads_count: Array.isArray(before.body?.spreads) ? before.body.spreads.length : null,
    spreads_first: (before.body?.spreads ?? []).slice(0, 3),
    spreads_truncated: before.body?.spreads_truncated ?? null,
    project: before.body?.project ?? null,
    scopes: before.body?.scopes ?? null,
  };
  log(`catalogue GET ${before.status} spreads=${dump.catalogue_before.spreads_count} truncated=${before.body?.spreads_truncated}`);

  const run = await api(page, "POST", `/api/projects/${PROJECT}/p6/summarize`, {
    contract_version: "p6-summarize.v1",
    scope: "open_projects",
    starting_wbs_id: null,
    summarize_to_wbs_level: null,
    expected_revisions: {},
    open_project_ids: [],
  });
  const firstProject = (run.body?.projects ?? [])[0] ?? null;
  dump.run = {
    status: run.status,
    top_keys: Object.keys(run.body ?? {}).sort(),
    verdict: run.body?.verdict ?? null,
    result: run.body?.result ?? null,
    error: run.body?.error ?? run.body?.code ?? null,
    project_keys: firstProject ? Object.keys(firstProject).sort() : [],
    project: firstProject,
  };
  log(`run POST ${run.status} project_keys=${JSON.stringify(dump.run.project_keys)}`);
  log(`run project=${JSON.stringify(firstProject)}`);

  const after = await api(page, "GET", `/api/projects/${PROJECT}/p6/summarize`);
  dump.catalogue_after = {
    status: after.status,
    spreads_count: Array.isArray(after.body?.spreads) ? after.body.spreads.length : null,
    spreads_first: (after.body?.spreads ?? []).slice(0, 5),
    spreads_modes: [...new Set((after.body?.spreads ?? []).map((row) => `${row.mode}/${row.subject_kind}/${row.metric}`))].slice(0, 12),
    spreads_truncated: after.body?.spreads_truncated ?? null,
    project: after.body?.project ?? null,
  };
  log(`catalogue GET after ${after.status} spreads=${dump.catalogue_after.spreads_count} modes=${JSON.stringify(dump.catalogue_after.spreads_modes)}`);

  // Raise the real dialog so the rendered markers can be read from the built bundle.
  const focused = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="tools"]');
    if (!trigger) return "no trigger";
    trigger.focus();
    return document.activeElement === trigger ? "ok" : "refused";
  })()`);
  dump.tools_trigger_focus = focused;
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "t", code: "KeyT", windowsVirtualKeyCode: 84, nativeVirtualKeyCode: 84, modifiers: 1 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "t", code: "KeyT", windowsVirtualKeyCode: 84, nativeVirtualKeyCode: 84, modifiers: 1 });
  await sleep(400);
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "z", code: "KeyZ", windowsVirtualKeyCode: 90, nativeVirtualKeyCode: 90 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "z", code: "KeyZ", windowsVirtualKeyCode: 90, nativeVirtualKeyCode: 90 });
  await page.waitForSelector(`${dialogSelector}[open]`, "summarize dialog", 20000);
  await sleep(2500);
  dump.dialog = await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(dialogSelector)});
    const text = (node) => (node?.textContent ?? "").trim();
    const rect = (node) => {
      if (!node) return null;
      const box = node.getBoundingClientRect();
      return { x: Math.round(box.x), y: Math.round(box.y), w: Math.round(box.width), h: Math.round(box.height) };
    };
    return {
      periodsState: text(dialog.querySelector("[data-summarize-periods-state]")),
      periodsStateRect: rect(dialog.querySelector("[data-summarize-periods-state]")),
      periodsRule: text(dialog.querySelector("[data-summarize-periods-rule]")),
      spreadsSection: Boolean(dialog.querySelector("[data-summarize-spreads]")),
      spreadRows: dialog.querySelectorAll("[data-summarize-spread]").length,
      spreadFirstRow: text(dialog.querySelector("[data-summarize-spread=\\"0\\"]")),
      spreadsTruncated: text(dialog.querySelector("[data-summarize-spreads-truncated]")),
      spreadsEmpty: text(dialog.querySelector("[data-summarize-spreads-empty]")),
      projectRows: [...dialog.querySelectorAll("[data-summarize-project]")].map((row) => ({
        id: row.dataset.summarizeProject,
        outcome: text(row.querySelector("[data-summarize-period-outcome]")),
        notes: [...row.querySelectorAll("[data-summarize-period-note]")].map((span) => ({
          marker: Object.keys(span.dataset)[0],
          text: text(span),
        })),
      })),
    };
  })()`);
  log(`dialog periodsState="${dump.dialog.periodsState}"`);
  log(`dialog periodsRule="${dump.dialog.periodsRule}"`);
  log(`dialog spreadRows=${dump.dialog.spreadRows} first="${dump.dialog.spreadFirstRow}"`);
  log(`dialog projectRows=${JSON.stringify(dump.dialog.projectRows)}`);

  // The Administration preferences tab, as the built bundle renders it.
  await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="administration"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (button) button.click();
  })()`);
  await page.waitForSelector("[data-administration-page] [data-admin-tab]", "administration tabs", 20000);
  await sleep(600);
  await page.click('[data-admin-tab="preferences"]');
  await sleep(1200);
  dump.administration = await page.evaluate(`(() => {
    const page = document.querySelector("[data-administration-page]");
    const section = page.querySelector("[data-admin-summarize-section]");
    const text = (node) => (node?.textContent ?? "").trim();
    const rect = (node) => {
      if (!node) return null;
      const box = node.getBoundingClientRect();
      return { x: Math.round(box.x), y: Math.round(box.y), w: Math.round(box.width), h: Math.round(box.height) };
    };
    return {
      activeTab: page.querySelector("[data-admin-body]")?.dataset.adminActiveTab ?? null,
      sectionPresent: Boolean(section),
      legend: text(section?.querySelector("legend")),
      controls: [...(section?.querySelectorAll("[data-admin-summarize-by-calendar],[data-admin-summarize-wbs-interval],[data-admin-summarize-resource-interval],[data-admin-summarize-by-financial]") ?? [])].map((node) => ({
        marker: Object.keys(node.dataset).find((key) => key.startsWith("adminSummarize")),
        tag: node.tagName,
        checked: node.checked ?? null,
        value: node.value ?? null,
        options: node.tagName === "SELECT" ? [...node.options].map((option) => option.value) : null,
        rect: rect(node),
      })),
      hint: text(section?.querySelector("[data-admin-summarize-hint]") ?? page.querySelector("[data-admin-summarize-hint]")),
      hintInSection: Boolean(section?.querySelector("[data-admin-summarize-hint]")),
    };
  })()`);
  log(`administration activeTab=${dump.administration.activeTab} section=${dump.administration.sectionPresent}`);
  log(`administration controls=${JSON.stringify(dump.administration.controls)}`);
  log(`administration hint="${dump.administration.hint}" inSection=${dump.administration.hintInSection}`);

  writeFileSync(join(outDir, "shapes.json"), JSON.stringify(dump, null, 2));
  log(`\nwrote ${join(outDir, "shapes.json")}`);
  await page.cdp.send("Browser.close").catch(() => {});
}

main().then(
  () => {
    process.stdout.write("probe_exit=0\n");
    process.exit(0);
  },
  (error) => {
    process.stdout.write(`probe_exit=1 ${String(error && error.stack ? error.stack : error)}\n`);
    writeFileSync(join(outDir, "shapes.json"), JSON.stringify({ ...dump, fatal: String(error) }, null, 2));
    process.exit(1);
  },
);
