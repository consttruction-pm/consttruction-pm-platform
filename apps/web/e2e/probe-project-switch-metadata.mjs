#!/usr/bin/env node
/**
 * Diagnostic probe for projects-v26 scenario 05
 * "WAIT_TIMEOUT: authoritative record for preview-nse-02".
 *
 * The wait needs two things at once: no [data-project-metadata-pending] marker
 * and the Projects table marking preview-nse-02 as the current row. This probe
 * opens the second project the same way the spec does and dumps every part of
 * that condition plus the server record, so the timeout can be attributed to
 * the product (metadata never settles / row not marked) or to the test selector.
 *
 * Usage: CUBI_PREVIEW_URL=http://127.0.0.1:4700 node e2e/probe-project-switch-metadata.mjs
 */
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4700";

async function dom(page) {
  return page.evaluate(`(() => ({
    path: location.pathname + location.search,
    workspaceProject: document.querySelector(".cp-workspace")?.dataset?.project ?? null,
    pendingMarker: Boolean(document.querySelector("[data-project-metadata-pending]")),
    pendingRows: [...document.querySelectorAll("[data-project-metadata-pending]")].map((el) => el.dataset.projectRow ?? el.closest("tr")?.dataset?.projectRow ?? el.tagName),
    currentRow: document.querySelector('.cp-project-table tbody tr[aria-current="true"]')?.dataset?.projectRow ?? null,
    tableRows: [...document.querySelectorAll(".cp-project-table tbody tr[data-project-row]")].map((row) => row.dataset.projectRow),
    projectsWindow: Boolean(document.querySelector("[data-project-table]")),
    openButtons: [...document.querySelectorAll("[data-project-open]")].map((b) => b.dataset.projectOpen),
  }))()`);
}

async function main() {
  console.log(JSON.stringify(await waitForHttp(`${baseUrl}/preview/health`, 30000)).slice(0, 60));
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  try {
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fproject%3Dpreview-rps-01%26view%3Dlive`, null, "login");
    await page.evaluate(`(() => { document.querySelector('button[name="role"][value="planner"]')?.click(); return true; })()`);
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project card");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "rows");
    await sleep(600);
    console.log(`boot ${JSON.stringify(await dom(page))}`);

    const api = await page.evaluate(`fetch("/api/projects/preview-nse-02").then((r) => r.status + " " + JSON.stringify(r.ok ? Object.keys(r.headers ?? {}) : {})).catch((e) => String(e))`);
    console.log(`api nse-02 ${api}`);
    const record = await page.evaluate(`fetch("/api/projects/preview-nse-02").then((r) => r.json()).then((j) => JSON.stringify(j).slice(0, 300))`);
    console.log(`record ${record}`);

    // Open the Projects window exactly as the spec does, then switch projects.
    const opened = await page.evaluate(`(() => {
      const buttons = [...document.querySelectorAll('[data-menu="project"]')];
      const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
      if (!button) return false;
      button.click();
      return true;
    })()`);
    console.log(`project menu clicked ${opened}`);
    await sleep(2500);
    console.log(`after opening ${JSON.stringify(await dom(page))}`);

    const clicked = await page.evaluate(`(() => { const b = document.querySelector('[data-project-open="preview-nse-02"]'); if (!b) return false; b.click(); return true; })()`);
    console.log(`clicked open ${clicked}`);
    for (const wait of [1500, 4000, 8000]) {
      await sleep(wait);
      console.log(`t+${wait} ${JSON.stringify(await dom(page))}`);
    }
  } catch (error) {
    console.log(`PROBE_ERROR ${error && error.message ? error.message : error}`);
  } finally {
    try { page?.cdp?.close(); chrome?.cdp?.close(); await chrome?.stop?.(); } catch { /* best effort */ }
  }
}

main().catch((error) => {
  process.stderr.write(`${error?.stack ?? error}\n`);
  process.exitCode = 1;
});
