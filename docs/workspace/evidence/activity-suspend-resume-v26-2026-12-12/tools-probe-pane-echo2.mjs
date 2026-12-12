#!/usr/bin/env node
/**
 * Second pane probe: does a successful submit reach the displayed fields, and from where?
 *
 * The first probe hit REVISION_CONFLICT because it cleared the record out of band, which proved the pane
 * keeps its own revision and re-renders without refetching. This probe loads the pane fresh, submits the
 * pair through the form, and then asks the two read paths the client could be drawing from - the activity
 * list and the single activity - whether the served JSON carries the days, plus the pane fields each
 * second for twelve seconds. That separates "the pane never learns" from "the list DTO drops the pair".
 */

import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp } from
  "file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-util002c/apps/web/e2e/preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4392";
const PROJECT = "preview-rps-01";
const TARGET = "A130";
const OTHER = "A140";
const RUN = "2026-10-14";
const RES = "2026-10-19";
const FORM = '#cp-details [data-details-form="suspend-resume"]';

const fields = `((() => {
  const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
  const form = panel?.querySelector(${JSON.stringify(FORM)});
  return {
    pair: [...(panel?.querySelectorAll(".cp-detail-field") ?? [])]
      .map((f) => [(f.querySelector(".cp-detail-label")?.textContent ?? "").trim(), (f.querySelector(".cp-detail-value")?.textContent ?? "").trim()])
      .filter(([label]) => /^suspend$|^resume$/i.test(label)),
    inputs: [...(form?.querySelectorAll("input") ?? [])].map((i) => i.value),
    message: form?.querySelector("[data-details-form-message]")?.textContent?.trim()?.slice(0, 70) ?? "",
    selected: panel?.querySelector(".cp-detail-selected")?.textContent?.trim()?.slice(0, 30) ?? null,
  };
})())`;

const reads = `(async () => {
  const single = await (await fetch(${JSON.stringify(`/api/projects/${PROJECT}/p6/activities/${TARGET}`)}, { credentials: "same-origin" })).json();
  const list = await (await fetch(${JSON.stringify(`/api/projects/${PROJECT}/p6/activities`)}, { credentials: "same-origin" })).json();
  const items = (list.activities ?? []).map((entry) => entry.activity ?? entry);
  const row = items.find((entry) => entry.activity_id === ${JSON.stringify(TARGET)}) ?? null;
  const shape = (activity) => activity ? ({
    hasSuspend: "suspend_date" in activity,
    suspend: activity.suspend_date === undefined ? "(absent)" : JSON.stringify(activity.suspend_date),
    revision: activity.record_revision ?? null,
    nulls: Object.values(activity).filter((value) => value === null).length,
    keys: Object.keys(activity).length,
  }) : null;
  return { single: shape(single.activity), list: shape(row), listTopKeys: Object.keys(list).slice(0, 6) };
})()`;

const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
console.log("health", health.status);
const chrome = await launchChrome();
const page = new Page(chrome.cdp);
await page.initialize();
const api = [];
page.cdp.on("Network.requestWillBeSent", (params) => {
  const url = params.request?.url ?? "";
  if (url.includes("/api/")) api.push(`${params.request.method} ${url.replace(baseUrl, "").slice(0, 70)}`);
});

const openStatus = async () => {
  await page.evaluate(`(() => { document.querySelector('#cp-details [data-detail-tab="status"]')?.click(); return true; })()`);
  await page.waitFor(`(() => {
    const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
    return Boolean(panel) && !panel.querySelector("[data-details-loading]") && Boolean(panel.querySelector(${JSON.stringify(FORM)}));
  })()`, "status pane", 20000);
  await sleep(400);
};
const pick = async (id) => {
  await page.evaluate(`(() => {
    const row = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
      .find((c) => c.dataset.activityId === ${JSON.stringify(id)});
    row?.scrollIntoView({ block: "center" }); row?.click(); return true;
  })()`);
  await sleep(1400);
};

try {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  await page.evaluate(`(() => { document.querySelector('button[name="role"][value="planner"]')?.click(); return true; })()`);
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "rows", 30000);
  await sleep(1500);
  await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    select.value = "en"; select.dispatchEvent(new Event("change", { bubbles: true })); return true;
  })()`);
  await page.waitFor(`document.documentElement.lang === "en"`, "en language", 20000);
  await sleep(1000);
  await page.evaluate(`(() => {
    const pane = document.querySelector("#cp-details");
    const hidden = !pane || pane.hidden || pane.getClientRects().length === 0;
    if (hidden) [...document.querySelectorAll(".cp-details-toggle")].find((b) => b.getClientRects().length)?.click();
    return true;
  })()`);
  await sleep(900);

  // A clean record, then a pane loaded from scratch so its revision is the current one.
  const cleared = await page.evaluate(`(async () => {
    const path = ${JSON.stringify(`/api/projects/${PROJECT}/p6/activities/${TARGET}`)};
    const read = await (await fetch(path, { credentials: "same-origin" })).json();
    const response = await fetch(path, {
      method: "PATCH", credentials: "same-origin", headers: { "content-type": "application/json" },
      body: JSON.stringify({ contract_version: "p6-activity-master-api.v1", expected_revision: read.activity.record_revision, suspend_date: null, resume_date: null }),
    });
    return { status: response.status, revision: read.activity.record_revision };
  })()`, { awaitPromise: true });
  console.log("route clear", JSON.stringify(cleared));

  await pick(OTHER);
  await pick(TARGET);
  await openStatus();
  console.log("fresh pane", JSON.stringify(await page.evaluate(fields)));
  console.log("reads before", JSON.stringify(await page.evaluate(reads, { awaitPromise: true })));

  const submitted = await page.evaluate(`(() => {
    const form = document.querySelector(${JSON.stringify(FORM)});
    const write = (id, value) => {
      const input = document.getElementById(id);
      if (!input) return false;
      input.value = value;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    };
    if (!write("detail-form-suspend-resume-suspend", ${JSON.stringify(RUN)})) return false;
    if (!write("detail-form-suspend-resume-resume", ${JSON.stringify(RES)})) return false;
    form.requestSubmit();
    return true;
  })()`);
  console.log("submit", submitted);
  for (let i = 1; i <= 12; i += 1) {
    await sleep(1000);
    const state = await page.evaluate(fields);
    console.log(`  t+${i}s`, JSON.stringify(state));
    if (state.pair.length === 2 && state.pair[0][1] === RUN && state.pair[1][1] === RES) {
      console.log(`  the pane echoed the pair at t+${i}s`);
      break;
    }
  }
  console.log("reads after", JSON.stringify(await page.evaluate(reads, { awaitPromise: true })));
  console.log("api tail", JSON.stringify(api.slice(-14)));
} finally {
  await chrome.stop();
}
