#!/usr/bin/env node
/**
 * Shape probe 2 for the TOOLS-005 witness (throwaway, not evidence).
 *
 * Probe 1 showed preview-rps-01 answers `no-timephased-assignment-rows`, so a marked run stores no
 * spread there. This probe finds which preview projects really hold time-phased assignment buckets
 * through the documented read route, and whether a bucket can be typed through the documented
 * RES-007 write route, so the witness stages its data the way the product does instead of
 * injecting a fixture.
 *
 * Usage: CUBI_PREVIEW_URL=http://127.0.0.1:4291 node e2e/probe-tools005-periods.mjs
 */

import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4291";
const outDir = join(artifactsDir, "probe-tools005");
mkdirSync(outDir, { recursive: true });
const dump = { baseUrl, projects: {} };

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
  await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection", 30000);
  await page.click('[data-project-id="preview-rps-01"]');
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(1200);

  const listing = await api(page, "GET", "/api/projects");
  const ids = (listing.body?.projects ?? listing.body ?? []).map?.((row) => row.project_id ?? row.id) ?? [];
  dump.project_list = { status: listing.status, ids, keys: Object.keys(listing.body ?? {}).sort() };
  console.log(`projects ${JSON.stringify(dump.project_list)}`);

  for (const id of [...new Set([...ids, "preview-rps-01"])]) {
    const periods = await api(page, "GET", `/api/projects/${id}/p6/resource-assignment-periods`);
    const rows = periods.body?.periods ?? [];
    const assignments = await api(page, "GET", `/api/projects/${id}/p6/resource-assignments`);
    const asg = assignments.body?.assignments ?? assignments.body?.items ?? [];
    dump.projects[id] = {
      periods_status: periods.status,
      periods_count: Array.isArray(rows) ? rows.length : null,
      periods_first: (rows ?? []).slice(0, 2),
      assignments_status: assignments.status,
      assignments_count: Array.isArray(asg) ? asg.length : null,
      assignments_keys: asg[0] ? Object.keys(asg[0]).sort() : [],
      assignments_first: (asg ?? []).slice(0, 1),
    };
    console.log(`${id}: periods=${dump.projects[id].periods_count} assignments=${dump.projects[id].assignments_count}`);
  }

  // Type one future bucket on the first assignment of preview-rps-01 through the RES-007 route.
  const target = "preview-rps-01";
  const asg = dump.projects[target].assignments_first?.[0] ?? null;
  if (asg) {
    const assignmentId = asg.assignment_id ?? asg.id ?? null;
    const day = "2027-03-15";
    const plan = await api(page, "POST", `/api/projects/${target}/p6/resource-assignment-periods/plan`, {
      assignment_id: assignmentId,
      period_start: day,
      planned_units: 8,
      planned_cost: 400,
      timescale: "day",
      interval: "day",
      not_started: true,
    });
    dump.plan = { assignment_id: assignmentId, status: plan.status, body: plan.body };
    console.log(`plan ${plan.status} ${JSON.stringify(plan.body).slice(0, 400)}`);
    const after = await api(page, "GET", `/api/projects/${target}/p6/resource-assignment-periods`);
    dump.periods_after_plan = {
      status: after.status,
      count: (after.body?.periods ?? []).length,
      first: (after.body?.periods ?? []).slice(0, 3),
    };
    console.log(`periods after plan=${dump.periods_after_plan.count} ${JSON.stringify(dump.periods_after_plan.first).slice(0, 500)}`);
    const run = await api(page, "POST", `/api/projects/${target}/p6/summarize`, {
      contract_version: "p6-summarize.v1",
      scope: "open_projects",
      starting_wbs_id: null,
      summarize_to_wbs_level: null,
      expected_revisions: {},
      open_project_ids: [],
    });
    const row = (run.body?.projects ?? [])[0] ?? null;
    dump.run_after_plan = {
      status: run.status,
      spreads_written: row?.spreads_written ?? null,
      modes_applied: row?.period_modes_applied ?? null,
      notes: row?.period_notes ?? null,
    };
    console.log(`run after plan ${JSON.stringify(dump.run_after_plan)}`);
    const catalogue = await api(page, "GET", `/api/projects/${target}/p6/summarize`);
    dump.catalogue_after_plan = {
      spreads_count: (catalogue.body?.spreads ?? []).length,
      spreads_first: (catalogue.body?.spreads ?? []).slice(0, 4),
      truncated: catalogue.body?.spreads_truncated ?? null,
    };
    console.log(`catalogue spreads=${dump.catalogue_after_plan.spreads_count} ${JSON.stringify(dump.catalogue_after_plan.spreads_first)}`);
  }

  writeFileSync(join(outDir, "periods.json"), JSON.stringify(dump, null, 2));
  console.log(`wrote ${join(outDir, "periods.json")}`);
  await page.cdp.send("Browser.close").catch(() => {});
}

main().then(
  () => { console.log("probe2_exit=0"); process.exit(0); },
  (error) => { console.log(`probe2_exit=1 ${String(error && error.stack ? error.stack : error)}`); process.exit(1); },
);
