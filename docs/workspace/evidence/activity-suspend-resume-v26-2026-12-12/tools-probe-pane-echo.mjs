#!/usr/bin/env node
/**
 * Pane-refresh probe for witness run 4's scenario 03 (fresh --reset seed, port 4392).
 *
 * Run 4 stored the pair (the route answered 200 and reads it back) while the details pane still painted
 * the empty marker 1.2 s after submit, so the two explanations have to be separated: a re-render that is
 * merely slower on a cold seeded database, versus a pane that never learns the stored days. This sets the
 * interface to the same locale scenario 03 uses, clears the pair through the route first, then repeats
 * the harness submit and polls every field label and value in the Status panel for 15 seconds.
 */

import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp } from
  "file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-util002c/apps/web/e2e/preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4392";
const PROJECT = "preview-rps-01";
const TARGET = "A130";
const RUN = "2026-10-14";
const RES = "2026-10-19";
const FORM = '#cp-details [data-details-form="suspend-resume"]';

const readFields = `((() => {
  const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
  const fields = [...(panel?.querySelectorAll(".cp-detail-field") ?? [])].map((field) => ({
    label: (field.querySelector(".cp-detail-label")?.textContent ?? "").trim(),
    value: (field.querySelector(".cp-detail-value")?.textContent ?? "").trim(),
  }));
  const form = panel?.querySelector(${JSON.stringify(FORM)});
  return {
    fields,
    inputs: [...(form?.querySelectorAll("input") ?? [])].map((i) => i.id + "=" + i.value),
    loading: Boolean(panel?.querySelector("[data-details-loading]")),
    message: form?.querySelector("[data-details-form-message]")?.textContent?.trim()?.slice(0, 70) ?? "",
    lang: document.documentElement.lang,
    grid: (() => {
      const row = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
        .find((c) => c.dataset.activityId === ${JSON.stringify(TARGET)});
      return row ? [...row.querySelectorAll("td")].map((c) => c.textContent.trim()).slice(5, 7) : null;
    })(),
  };
})())`;

const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
console.log("health", health.status);
const chrome = await launchChrome();
const page = new Page(chrome.cdp);
await page.initialize();
const api = [];
page.cdp.on("Network.requestWillBeSent", (params) => {
  const url = params.request?.url ?? "";
  if (url.includes("/api/")) api.push(`${params.request.method} ${url.replace(baseUrl, "")}`);
});

try {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  await page.evaluate(`(() => { document.querySelector('button[name="role"][value="planner"]')?.click(); return true; })()`);
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "rows", 30000);
  await sleep(1500);

  // Same selector the harness uses, so the pane is read in the locale scenario 03 reads it in.
  const changed = await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = "en";
    if (select.value !== "en") return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  console.log("language set to en:", changed);
  await page.waitFor(`document.documentElement.lang === "en"`, "en language", 20000);
  await sleep(1200);

  await page.evaluate(`(() => {
    const pane = document.querySelector("#cp-details");
    const hidden = !pane || pane.hidden || pane.getClientRects().length === 0;
    if (hidden) [...document.querySelectorAll(".cp-details-toggle")].find((b) => b.getClientRects().length)?.click();
    return true;
  })()`);
  await sleep(900);
  await page.evaluate(`(() => {
    const row = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
      .find((c) => c.dataset.activityId === ${JSON.stringify(TARGET)});
    row?.scrollIntoView({ block: "center" }); row?.click(); return true;
  })()`);
  await sleep(1200);
  await page.evaluate(`(() => { document.querySelector('#cp-details [data-detail-tab="status"]')?.click(); return true; })()`);
  await page.waitFor(`(() => {
    const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
    return Boolean(panel) && !panel.querySelector("[data-details-loading]") && Boolean(panel.querySelector(${JSON.stringify(FORM)}));
  })()`, "suspend pane", 20000);
  await sleep(500);

  // Start from a clean record so the empty marker is the state under test.
  const cleared = await page.evaluate(`(async () => {
    const path = ${JSON.stringify(`/api/projects/${PROJECT}/p6/activities/${TARGET}`)};
    const read = await (await fetch(path, { credentials: "same-origin" })).json();
    const revision = read.activity.record_revision;
    const response = await fetch(path, {
      method: "PATCH", credentials: "same-origin",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ contract_version: "p6-activity-master-api.v1", expected_revision: revision, suspend_date: null, resume_date: null }),
    });
    return { status: response.status, revision };
  })()`, { awaitPromise: true });
  console.log("cleared through the route", JSON.stringify(cleared));

  // Re-open the pane so it reloads from the just-cleared record, exactly as a user returning to it.
  await page.evaluate(`(() => { document.querySelector('#cp-details [data-detail-tab="general"]')?.click(); return true; })()`);
  await sleep(600);
  await page.evaluate(`(() => { document.querySelector('#cp-details [data-detail-tab="status"]')?.click(); return true; })()`);
  await page.waitFor(`(() => {
    const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
    return Boolean(panel) && !panel.querySelector("[data-details-loading]") && Boolean(panel.querySelector(${JSON.stringify(FORM)}));
  })()`, "suspend pane after clear", 20000);
  await sleep(500);
  console.log("pane before submit", JSON.stringify(await page.evaluate(readFields)));

  const submitted = await page.evaluate(`(() => {
    const form = document.querySelector(${JSON.stringify(FORM)});
    const write = (id, value) => {
      const input = document.getElementById(id);
      if (!input) return false;
      input.value = value;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
      return input.value === value;
    };
    if (!write("detail-form-suspend-resume-suspend", ${JSON.stringify(RUN)})) return false;
    if (!write("detail-form-suspend-resume-resume", ${JSON.stringify(RES)})) return false;
    form.requestSubmit();
    return true;
  })()`);
  console.log("submit", submitted);
  for (let i = 1; i <= 15; i += 1) {
    await sleep(1000);
    const state = await page.evaluate(readFields);
    const wanted = state.fields.filter((f) => /suspend|resume/i.test(f.label));
    console.log(`  t+${i}s fields`, JSON.stringify(wanted), "inputs", JSON.stringify(state.inputs), "grid", JSON.stringify(state.grid), "msg", JSON.stringify(state.message));
    if (wanted.length === 2 && wanted[0].value === RUN && wanted[1].value === RES) {
      console.log(`  pane echoed the saved pair at t+${i}s`);
      break;
    }
  }
  console.log("api tail", JSON.stringify(api.slice(-12)));
} finally {
  await chrome.stop();
}
