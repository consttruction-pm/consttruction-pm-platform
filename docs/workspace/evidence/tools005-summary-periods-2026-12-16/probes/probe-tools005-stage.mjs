#!/usr/bin/env node
/**
 * Shape probe 4 for the TOOLS-005 witness (throwaway, not evidence).
 *
 * The three demo projects hold no time-phased assignment rows and the reference projects stall the
 * page's main thread on this host, so the witness has to create its own spread data on
 * preview-rps-01. This probe checks that an assignment and two monthly buckets can be written
 * through the documented routes the Resource Assign window and its Spreadsheet tab post to, and
 * what a marked summarize run then stores.
 *
 * Usage: CUBI_PREVIEW_URL=http://127.0.0.1:4291 node e2e/probe-tools005-stage.mjs
 */

import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4291";
const outDir = join(artifactsDir, "probe-tools005");
mkdirSync(outDir, { recursive: true });
const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const ASSIGNMENT = `T5-STAGE-${stamp}`;
const dump = { baseUrl, project: PROJECT, assignment: ASSIGNMENT };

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

async function main() {
  await waitForHttp(`${baseUrl}/preview/health`, 30000);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Project administrator"));
    if (button) button.click();
  })()`);
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project card", 30000);
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(1500);

  dump.grid = await page.evaluate(`(() => ({
    activities: [...document.querySelectorAll('#cp-activity-grid tbody tr[data-activity-id]')].slice(0, 4).map((row) => row.dataset.activityId),
  }))()`);
  const activityId = dump.grid.activities[0];
  console.log(`grid activities ${JSON.stringify(dump.grid.activities)}`);

  const resources = await api(page, "GET", `/api/projects/${PROJECT}/p6/resources`);
  const list = resources.body?.resources ?? [];
  dump.resources = {
    status: resources.status,
    count: list.length,
    keys: list[0] ? Object.keys(list[0]).sort() : [],
    first: list.slice(0, 2),
    ids: list.map((item) => item.resource?.resource_id ?? item.resource_id).filter(Boolean).slice(0, 6),
  };
  console.log(`resources ${resources.status} ids=${JSON.stringify(dump.resources.ids)}`);
  const resourceId = dump.resources.ids[0] ?? "RPS-CIVIL-CREW";

  const create = await api(page, "POST", `/api/projects/${PROJECT}/p6/resource-assignments`, {
    contract_version: "p6-resource-write-api.v1",
    assignment_id: ASSIGNMENT,
    activity_id: activityId,
    resource_id: resourceId,
    units: 20,
    remaining_units: 20,
    planned_cost: 2000,
    remaining_cost: 2000,
    unit: "h",
    currency: "USD",
  });
  dump.create_assignment = { status: create.status, body: create.body };
  console.log(`create assignment ${create.status} ${JSON.stringify(create.body).slice(0, 300)}`);

  const periods = [];
  for (const [period_start, units, cost] of [["2026-10-01", 8, 800], ["2026-11-01", 12, 1200]]) {
    const write = await api(page, "POST", `/api/projects/${PROJECT}/p6/resource-assignment-periods`, {
      assignment_id: ASSIGNMENT,
      activity_id: activityId,
      resource_id: resourceId,
      period_start,
      units,
      cost,
    });
    periods.push({ period_start, status: write.status, body: write.body });
    console.log(`period ${period_start} ${write.status} ${JSON.stringify(write.body).slice(0, 240)}`);
  }
  dump.periods = periods;

  const readPeriods = await api(page, "GET", `/api/projects/${PROJECT}/p6/resource-assignment-periods`);
  dump.periods_read = {
    status: readPeriods.status,
    count: (readPeriods.body?.periods ?? []).length,
    rows: (readPeriods.body?.periods ?? []).filter((row) => row.assignment_id === ASSIGNMENT),
  };
  console.log(`periods read ${dump.periods_read.count} ${JSON.stringify(dump.periods_read.rows)}`);

  const prefs = await api(page, "GET", `/api/projects/${PROJECT}/administration/preferences`);
  console.log(`preferences ${prefs.status} ${JSON.stringify(prefs.body?.summarize_periods)} revision=${prefs.body?.revision}`);
  const run = await api(page, "POST", `/api/projects/${PROJECT}/p6/summarize`, {
    contract_version: "p6-summarize.v1", scope: "open_projects", starting_wbs_id: null,
    summarize_to_wbs_level: null, expected_revisions: {}, open_project_ids: [],
  });
  const row = (run.body?.projects ?? []).find((item) => item.project_id === PROJECT) ?? null;
  dump.run = {
    status: run.status,
    top_keys: Object.keys(run.body ?? {}).sort(),
    project: row ? {
      rows: row.rows_written, spreads: row.spreads_written, selected: row.period_modes_selected,
      applied: row.period_modes_applied, replaced: row.period_modes_replaced, notes: row.period_notes,
      read: row.summarize_periods_read, revision: row.record_revision, stamp: row.summarized_at,
    } : null,
    keys: row ? Object.keys(row).sort() : [],
  };
  console.log(`run ${run.status} ${JSON.stringify(dump.run.project)}`);
  console.log(`run top keys ${JSON.stringify(dump.run.top_keys)}`);

  const catalogue = await api(page, "GET", `/api/projects/${PROJECT}/p6/summarize`);
  const spreads = catalogue.body?.spreads ?? [];
  dump.catalogue = {
    status: catalogue.status,
    spreads: spreads.length,
    truncated: catalogue.body?.spreads_truncated ?? null,
    keys: spreads[0] ? Object.keys(spreads[0]).sort() : [],
    first: spreads.slice(0, 6),
    modes: [...new Set(spreads.map((item) => `${item.mode}|${item.subject_kind}|${item.interval}|${item.metric}`))],
  };
  console.log(`catalogue spreads=${spreads.length} truncated=${dump.catalogue.truncated}`);
  console.log(`spread modes ${JSON.stringify(dump.catalogue.modes)}`);
  console.log(`spread rows ${JSON.stringify(dump.catalogue.first)}`);

  writeFileSync(join(outDir, "stage.json"), JSON.stringify(dump, null, 2));
  console.log(`wrote ${join(outDir, "stage.json")}`);
  await page.cdp.send("Browser.close").catch(() => {});
}

main().then(
  () => { console.log("probe4_exit=0"); process.exit(0); },
  (error) => { console.log(`probe4_exit=1 ${String(error && error.stack ? error.stack : error)}`); process.exit(1); },
);
