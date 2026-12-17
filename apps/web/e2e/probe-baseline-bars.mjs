#!/usr/bin/env node
/**
 * Diagnostic probe for activity-baseline-v26 "the Gantt did not draw the stored
 * baseline bars".
 *
 * The baseline this run depends on is already stored in the probe database
 * (BL-PROBE-1, PRIMARY, 13 activity windows). The probe reproduces the product
 * read path - open the project, let the shell load the baseline, then dump every
 * stage of the chain the spec depends on:
 *
 *   1. GET /p6/baselines exactly as the page sees it (envelope vs flat record)
 *   2. GET /p6/baselines/{id}/activities rows
 *   3. the rendered Gantt bar kinds and the status bar baseline text
 *   4. the Layout Options toggle state
 *
 * Usage: CUBI_PREVIEW_URL=http://127.0.0.1:4738 node e2e/probe-baseline-bars.mjs
 */
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, pinWorkspaceLanguage } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4738";
const PROJECT = "preview-rps-01";
const out = [];
const say = (line) => { out.push(line); process.stdout.write(`${line}\n`); };

async function main() {
  await waitForHttp(`${baseUrl}/preview/health`, 30000);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  const errors = [];
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    errors.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown");
  });
  try {
    await page.initialize();
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fproject%3D${PROJECT}%26view%3Dlive`, null, "login");
    await page.evaluate(`(() => { document.querySelector('button[name="role"][value="planner"]')?.click(); return true; })()`);
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project card");
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "rows");
    await pinWorkspaceLanguage(page, "en");
    await page.navigate(`${baseUrl}/app?project=${PROJECT}&view=live`, "#cp-activity-grid tbody tr[data-activity-id]", "reopen");
    await sleep(2500);

    say(`api ${JSON.stringify(await page.evaluate(`(async () => {
      const list = await (await fetch("/api/projects/${PROJECT}/p6/baselines")).json().catch(() => null);
      const first = (list?.baselines ?? [])[0] ?? null;
      const id = first?.baseline?.baseline_id ?? first?.baseline_id ?? null;
      const acts = id ? await (await fetch("/api/projects/${PROJECT}/p6/baselines/" + id + "/activities")).json().catch(() => null) : null;
      return {
        listKeys: list ? Object.keys(list) : null,
        itemKeys: first ? Object.keys(first) : null,
        innerKeys: first?.baseline ? Object.keys(first.baseline) : null,
        id,
        activityCount: (acts?.activities ?? []).length,
        firstActivity: (acts?.activities ?? [])[0] ?? null,
      };
    })()`, { awaitPromise: true }))}`);

    say(`render ${JSON.stringify(await page.evaluate(`(() => {
      const kinds = {};
      for (const bar of document.querySelectorAll("#cp-gantt [data-gantt-bar-kind]")) {
        const k = bar.dataset.ganttBarKind;
        kinds[k] = (kinds[k] ?? 0) + 1;
      }
      const status = document.querySelector("[data-chrome-baseline]")?.textContent?.trim() ?? null;
      const toggle = document.querySelector("[data-layout-baseline]");
      const cells = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")].slice(0, 3).map((row) => row.dataset.activityId);
      return { kinds, status, toggle: toggle ? { checked: toggle.checked, disabled: toggle.disabled } : null, sampleActivities: cells };
    })()`))}`);

    say(`exceptions ${JSON.stringify(errors.slice(0, 3))}`);
  } catch (error) {
    say(`PROBE_ERROR ${error?.message ?? error}`);
    say(`exceptions ${JSON.stringify(errors.slice(0, 3))}`);
  } finally {
    try { page?.cdp?.close(); chrome?.cdp?.close(); await chrome?.stop?.(); } catch { /* best effort */ }
    writeFileSync(join(artifactsDir, "probe-baseline-bars.txt"), `${out.join("\n")}\n`, "utf8");
  }
}

main().catch((error) => {
  process.stderr.write(`${error?.stack ?? error}\n`);
  process.exitCode = 1;
});
