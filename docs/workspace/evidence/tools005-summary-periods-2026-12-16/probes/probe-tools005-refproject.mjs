#!/usr/bin/env node
/**
 * Shape probe 3 for the TOOLS-005 witness (throwaway, not evidence).
 *
 * Establishes what the witness may assert on the reference project that actually holds time-phased
 * assignment buckets: that the login card opens it, that a marked run stores calendar spreads the
 * catalogue then answers, whether its Financial Periods dictionary is empty (ch. 11 printed p. 10's
 * "data will not be summarized by financial period" path), and what a run with both boxes cleared
 * leaves standing.
 *
 * Usage: CUBI_PREVIEW_URL=http://127.0.0.1:4291 node e2e/probe-tools005-refproject.mjs
 */

import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4291";
const outDir = join(artifactsDir, "probe-tools005");
mkdirSync(outDir, { recursive: true });
const PROJECT = process.env.CUBI_PROBE_PROJECT || "CUBI-REF-001";
const dump = { baseUrl, project: PROJECT };

async function api(page, method, path, body) {
  // A reference project's first paint runs the schedule synchronously, and CDP's Runtime.evaluate
  // times out while the page's main thread is busy. Retry until the page answers.
  let lastError = null;
  for (let attempt = 0; attempt < 6; attempt += 1) {
    try {
      return await page.evaluate(`(async () => {
        const response = await fetch(${JSON.stringify(path)}, {
          method: ${JSON.stringify(method)},
          headers: { "Content-Type": "application/json" },
          ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
        });
        return { status: response.status, body: await response.json().catch(() => null) };
      })()`, { awaitPromise: true });
    } catch (error) {
      lastError = error;
      await sleep(5000);
    }
  }
  throw lastError;
}

async function settlePage(page, label) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    try {
      const answer = await page.evaluate(`(() => 1 + 1)()`);
      if (answer === 2) return true;
    } catch {
      // main thread still busy
    }
    await sleep(3000);
  }
  throw new Error(`page never settled: ${label}`);
}

async function main() {
  await waitForHttp(`${baseUrl}/preview/health`, 30000);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const cards = await page.evaluate(`(() => [...document.querySelectorAll("[data-project-id]")].map((node) => node.dataset.projectId))()`);
  dump.login_project_cards = cards;
  console.log(`login cards ${JSON.stringify(cards)}`);
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Project administrator"));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  dump.persona_clicked = clicked;
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "reference project card", 30000);
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await settlePage(page, "reference project shell");
  await sleep(2000);
  dump.shell = await page.evaluate(`(() => ({
    project: document.querySelector(".cp-workspace")?.dataset.project ?? null,
    activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
  }))()`);
  console.log(`shell ${JSON.stringify(dump.shell)}`);

  const prefs = await api(page, "GET", `/api/projects/${PROJECT}/administration/preferences`);
  dump.preferences = { status: prefs.status, summarize_periods: prefs.body?.summarize_periods ?? null, revision: prefs.body?.revision ?? null, keys: Object.keys(prefs.body ?? {}).sort() };
  console.log(`preferences ${prefs.status} ${JSON.stringify(dump.preferences.summarize_periods)} revision=${dump.preferences.revision}`);

  const fin = await api(page, "GET", `/api/projects/${PROJECT}/p6/financial-periods`);
  dump.financial_periods = { status: fin.status, keys: Object.keys(fin.body ?? {}).sort(), count: (fin.body?.periods ?? fin.body?.items ?? []).length, first: (fin.body?.periods ?? fin.body?.items ?? []).slice(0, 2) };
  console.log(`financial-periods ${fin.status} count=${dump.financial_periods.count} first=${JSON.stringify(dump.financial_periods.first)}`);

  const before = await api(page, "GET", `/api/projects/${PROJECT}/p6/summarize`);
  dump.catalogue_before = { status: before.status, spreads: (before.body?.spreads ?? []).length, truncated: before.body?.spreads_truncated ?? null, first: (before.body?.spreads ?? []).slice(0, 3), periods: before.body?.summarize_periods ?? null };
  console.log(`catalogue spreads before=${dump.catalogue_before.spreads} periods=${JSON.stringify(dump.catalogue_before.periods)}`);

  const run = await api(page, "POST", `/api/projects/${PROJECT}/p6/summarize`, {
    contract_version: "p6-summarize.v1", scope: "open_projects", starting_wbs_id: null,
    summarize_to_wbs_level: null, expected_revisions: {}, open_project_ids: [],
  });
  const rows = run.body?.projects ?? [];
  dump.run_calendar_only = {
    status: run.status,
    top_keys: Object.keys(run.body ?? {}).sort(),
    verdict: run.body?.verdict ?? null,
    summary: run.body?.summary ?? null,
    per_project: rows.map((row) => ({
      id: row.project_id, error: row.error, rows: row.rows_written, spreads: row.spreads_written,
      selected: row.period_modes_selected, applied: row.period_modes_applied, replaced: row.period_modes_replaced,
      notes: row.period_notes, read: row.summarize_periods_read,
    })),
  };
  console.log(`run ${run.status} ${JSON.stringify(dump.run_calendar_only.per_project)}`);
  console.log(`run top ${JSON.stringify(dump.run_calendar_only.top_keys)} verdict=${JSON.stringify(dump.run_calendar_only.verdict)} summary=${JSON.stringify(dump.run_calendar_only.summary)}`);

  const after = await api(page, "GET", `/api/projects/${PROJECT}/p6/summarize`);
  const spreads = after.body?.spreads ?? [];
  dump.catalogue_after = {
    spreads: spreads.length,
    truncated: after.body?.spreads_truncated ?? null,
    first: spreads.slice(0, 6),
    modes: [...new Set(spreads.map((row) => `${row.mode}|${row.subject_kind}|${row.interval}|${row.metric}`))].slice(0, 20),
    keys_sample: spreads[0] ? Object.keys(spreads[0]).sort() : [],
  };
  console.log(`catalogue spreads after=${spreads.length} truncated=${dump.catalogue_after.truncated}`);
  console.log(`spread modes ${JSON.stringify(dump.catalogue_after.modes)}`);
  console.log(`spread sample ${JSON.stringify(dump.catalogue_after.first.slice(0, 2))}`);

  // Both boxes marked.
  const putBoth = await api(page, "PUT", `/api/projects/${PROJECT}/administration/preferences`, {
    expected_revision: dump.preferences.revision,
    summarize_periods: { by_calendar: true, by_financial_period: true, wbs_interval: "month", resource_interval: "week" },
  });
  dump.put_both = { status: putBoth.status, revision: putBoth.body?.revision ?? null, error: putBoth.body?.error ?? putBoth.body?.code ?? null, summarize_periods: putBoth.body?.summarize_periods ?? null };
  console.log(`PUT both ${putBoth.status} revision=${dump.put_both.revision} error=${JSON.stringify(dump.put_both.error)} periods=${JSON.stringify(dump.put_both.summarize_periods)}`);

  const runBoth = await api(page, "POST", `/api/projects/${PROJECT}/p6/summarize`, {
    contract_version: "p6-summarize.v1", scope: "open_projects", starting_wbs_id: null,
    summarize_to_wbs_level: null, expected_revisions: {}, open_project_ids: [],
  });
  dump.run_both = {
    status: runBoth.status,
    per_project: (runBoth.body?.projects ?? []).map((row) => ({
      id: row.project_id, spreads: row.spreads_written, applied: row.period_modes_applied, notes: row.period_notes,
    })),
  };
  console.log(`run both ${runBoth.status} ${JSON.stringify(dump.run_both.per_project)}`);

  // Clear both boxes, run again, confirm the earlier spreads stay standing.
  const prefsNow = await api(page, "GET", `/api/projects/${PROJECT}/administration/preferences`);
  const putCleared = await api(page, "PUT", `/api/projects/${PROJECT}/administration/preferences`, {
    expected_revision: prefsNow.body?.revision,
    summarize_periods: { by_calendar: false, by_financial_period: false },
  });
  dump.put_cleared = { status: putCleared.status, summarize_periods: putCleared.body?.summarize_periods ?? null, error: putCleared.body?.error ?? null };
  console.log(`PUT cleared ${putCleared.status} ${JSON.stringify(dump.put_cleared.summarize_periods)} ${JSON.stringify(dump.put_cleared.error)}`);

  const runCleared = await api(page, "POST", `/api/projects/${PROJECT}/p6/summarize`, {
    contract_version: "p6-summarize.v1", scope: "open_projects", starting_wbs_id: null,
    summarize_to_wbs_level: null, expected_revisions: {}, open_project_ids: [],
  });
  dump.run_cleared = {
    status: runCleared.status,
    per_project: (runCleared.body?.projects ?? []).map((row) => ({
      id: row.project_id, rows: row.rows_written, spreads: row.spreads_written,
      selected: row.period_modes_selected, applied: row.period_modes_applied, notes: row.period_notes,
    })),
  };
  console.log(`run cleared ${runCleared.status} ${JSON.stringify(dump.run_cleared.per_project)}`);
  const afterCleared = await api(page, "GET", `/api/projects/${PROJECT}/p6/summarize`);
  dump.catalogue_after_cleared = {
    spreads: (afterCleared.body?.spreads ?? []).length,
    truncated: afterCleared.body?.spreads_truncated ?? null,
    periods: afterCleared.body?.summarize_periods ?? null,
  };
  console.log(`catalogue after cleared spreads=${dump.catalogue_after_cleared.spreads} periods=${JSON.stringify(dump.catalogue_after_cleared.periods)}`);

  writeFileSync(join(outDir, "refproject.json"), JSON.stringify(dump, null, 2));
  console.log(`wrote ${join(outDir, "refproject.json")}`);
  await page.cdp.send("Browser.close").catch(() => {});
}

main().then(
  () => { console.log("probe3_exit=0"); process.exit(0); },
  (error) => { console.log(`probe3_exit=1 ${String(error && error.stack ? error.stack : error)}`); process.exit(1); },
);
