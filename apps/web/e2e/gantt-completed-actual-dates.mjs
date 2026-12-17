#!/usr/bin/env node
/**
 * Browser-rendered witness for the completed-activity actual-dates fix (#2442), run against
 * the project that reported INVALID_GANTT_DATA.
 *
 * The HTTP sweep in docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder reads the
 * workspace route directly, so it never exercises the client path that rejected the payload:
 * validateGanttData in workspace-model.ts throws INVALID_GANTT_DATA and the page renders the
 * shell error card. This probe drives real headless Chrome through the existing preview harness,
 * opens CUBI-REF-003 in the browser, and asserts on what the rendered page and its own
 * authenticated read agree about: the completed activities publish the dates recorded in
 * activity_master, in the same order, with no crossed interval.
 *
 * The affected read answers in ~32 s on a warmed preview server against ~70 s cold on this
 * 2-core host, which matters because the client aborts a request at API_REQUEST_TIMEOUT_MS
 * (45 s, apps/web/src/client.ts:3). The probe therefore warms the route over plain HTTP before
 * opening the page and records both timings instead of changing that product budget.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4481 \
 *   CUBI_EXPECTED_JSON=<path to expected.json> \
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/gantt-completed-actual-dates.mjs
 */

import { mkdirSync, readFileSync, writeFileSync, copyFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page, launchChrome, waitForHttp, artifactsDir, gitHead,
} from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4481";
const expectedPath = process.env.CUBI_EXPECTED_JSON;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-14";
const label = process.env.CUBI_LABEL || "witness";
// Server-side read timings taken over plain HTTP before the browser opens, for the report only.
const warmTimings = process.env.CUBI_WARM_TIMINGS ? JSON.parse(process.env.CUBI_WARM_TIMINGS) : null;

if (!expectedPath) throw new Error("CUBI_EXPECTED_JSON is required");
const expected = JSON.parse(readFileSync(expectedPath, "utf-8"));
const projectId = expected.project_id;
const reported = expected.reported;

const outDir = join(artifactsDir, `gantt-completed-actual-dates-${label}`);
const evidenceDir = join(
  artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence",
  `gantt-browser-witness-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const gridRow = (id) => `#cp-activity-grid tbody tr[data-activity-id="${id}"]`;
const ganttRow = (id) => `#cp-gantt [data-gantt-activity-id="${id}"]`;
const primaryBar = (id) => `${ganttRow(id)} .cp-gantt-bar[data-gantt-bar-primary="true"]`;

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
  const file = `gantt-completed-actual-dates-${label}/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setViewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", {
    width, height, deviceScaleFactor: 1, mobile: false,
  });
  await sleep(400);
}

/**
 * Page.evaluate ceilings the CDP request at 30 s, which is shorter than one full re-render of
 * 180 Gantt rows on this 2-core host. These helpers keep the harness's own ceiling explicit; the
 * product's 45 s client abort is untouched and is measured separately as render latency.
 */
async function evalAt(page, expression, timeoutMs = 150000) {
  const response = await page.cdp.send("Runtime.evaluate", {
    expression, awaitPromise: false, returnByValue: true, userGesture: true,
  }, timeoutMs);
  if (response.exceptionDetails) {
    throw new Error(`PAGE_EVALUATION_FAILED: ${JSON.stringify(response.exceptionDetails).slice(0, 300)}`);
  }
  return response.result?.value;
}

async function waitAt(page, expression, label, timeoutMs = 120000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const value = await evalAt(page, expression);
    if (value) return value;
    await sleep(250);
  }
  throw new Error(`WAIT_TIMEOUT: ${label}`);
}

/**
 * The route read issued from inside the page, with the harness's own ceiling. The product's
 * client aborts at API_REQUEST_TIMEOUT_MS; this probe read is evidence about the published
 * payload, so it uses the harness ceiling and records its own duration instead.
 */
async function readWorkspaceInPage(page, timeoutMs = 150000) {
  const expression = `(() => {
    const startedAt = performance.now();
    return fetch("/api/v2/workspace/control-room/read", {
      headers: {
        "X-Tenant-Id": "cubi-preview-tenant",
        "X-Project-Id": ${JSON.stringify(projectId)},
        "X-Project-Revision": ${JSON.stringify(String(expected.revision))},
        "Accept": "application/json",
      },
      credentials: "same-origin",
    }).then((response) => response.status === 200
      ? response.text().then((text) => ({ ok: true, size: text.length, elapsedMs: Math.round(performance.now() - startedAt), payload: JSON.parse(text) }))
      : response.text().then((text) => ({ ok: false, status: response.status, body: text.slice(0, 300) })));
  })()`;
  const response = await page.cdp.send("Runtime.evaluate", {
    expression, awaitPromise: true, returnByValue: true, userGesture: true,
  }, timeoutMs);
  if (response.exceptionDetails) {
    throw new Error(`READ_FAILED: ${JSON.stringify(response.exceptionDetails).slice(0, 300)}`);
  }
  return response.result?.value;
}

function completedRecords() {
  return Object.entries(expected.completed).map(([id, pair]) => ({ id, start: pair[0], finish: pair[1] }));
}

async function main() {
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const report = {
    contract: "cubi-gantt-browser-witness.v1",
    label,
    measuredAt: new Date().toISOString(),
    baseUrl,
    projectId,
    revision: expected.revision,
    gitHead: gitHead(),
    testedCodeSha,
    expectedSource: expected.source,
    completedInDatabase: completedRecords().length,
    clientRequestBudgetMs: 45000,
    httpWarmReads: warmTimings,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
  };
  const writeReport = () => {
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "gantt-completed-actual-dates.json"), json);
    writeFileSync(join(evidenceDir, `gantt-completed-actual-dates-${label}.json`), json);
  };

  const chrome = await launchChrome();
  let page;
  page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });

  try {
    await setViewport(page, 1600, 900);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((r) => r.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const signedIn = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")]
        .find((item) => (item.textContent || "").trim().startsWith("Planner"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(signedIn, "Planner login button is missing");
    await page.waitForSelector(`[data-project-id="${projectId}"]`, "project selection", 60000);

    // The render is what the 45 s client budget governs, so time the click-to-rows interval.
    const clickAt = Date.now();
    await page.click(`[data-project-id="${projectId}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 120000);
    report.renderLatencyMs = Date.now() - clickAt;
    log(`  render latency after project click: ${report.renderLatencyMs} ms`);
    // No locale pin: every assertion below is on ISO date values and DOM attributes, which the
    // details pane renders identically in fa and en, and a locale change costs a full re-render.
    report.locale = await evalAt(page, `(() => document.documentElement.getAttribute("lang"))()`);

    await scenario("01", `${projectId} renders the workspace without INVALID_GANTT_DATA`, async () => {
      const shell = await evalAt(page, `(() => ({
        errorCard: Boolean(document.querySelector(".cp-shell-error")),
        errorText: (document.querySelector(".cp-shell-error")?.textContent || "").slice(0, 300),
        rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
        ganttRows: document.querySelectorAll("#cp-gantt [data-gantt-activity-id]").length,
        bars: document.querySelectorAll('#cp-gantt .cp-gantt-bar[data-gantt-bar-primary="true"]').length,
        ganttVisible: !document.querySelector("#cp-gantt")?.hasAttribute("hidden"),
      }))()`);
      const mentionsInvalid = [...exceptions, ...consoleErrors].filter((entry) => entry.includes("INVALID_GANTT_DATA"));
      assert(!shell.errorCard, `shell error card rendered: ${shell.errorText}`);
      assert(mentionsInvalid.length === 0, `INVALID_GANTT_DATA surfaced in the page: ${mentionsInvalid[0]}`);
      assert(shell.rows === expected.rows, `rendered ${shell.rows} grid rows, expected ${expected.rows}`);
      assert(shell.ganttRows === expected.rows, `rendered ${shell.ganttRows} Gantt rows, expected ${expected.rows}`);
      assert(shell.ganttVisible, "the Gantt pane is hidden");
      return { ...shell, renderLatencyMs: report.renderLatencyMs };
    });

    await scenario("02", "the browser's own authenticated read publishes the recorded actual dates", async () => {
      const read = await readWorkspaceInPage(page);
      assert(read?.ok, `control-room read failed in page: ${JSON.stringify(read).slice(0, 200)}`);
      const activities = read.payload?.workspace?.activities ?? read.payload?.activities ?? [];
      assert(activities.length === expected.rows, `payload has ${activities.length} activities, expected ${expected.rows}`);
      const byId = new Map(activities.map((item) => [String(item.id ?? item.activity_id), item]));
      const mismatches = [];
      let inverted = 0;
      for (const want of completedRecords()) {
        const row = byId.get(want.id);
        if (!row) { mismatches.push({ id: want.id, reason: "absent from payload" }); continue; }
        const g = row.gantt || {};
        if (g.start !== want.start || g.finish !== want.finish) {
          mismatches.push({ id: want.id, published: [g.start, g.finish], recorded: [want.start, want.finish] });
        }
        if (g.finish < g.start) inverted += 1;
      }
      assert(inverted === 0, `${inverted} completed activities publish an inverted interval`);
      assert(mismatches.length === 0, `${mismatches.length} completed activities disagree: ${JSON.stringify(mismatches.slice(0, 5))}`);
      return {
        bytes: read.size,
        pageReadElapsedMs: read.elapsedMs,
        activities: activities.length,
        completed_checked: completedRecords().length,
        published_equal_to_recorded: completedRecords().length,
      };
    });

    await scenario("03", "every completed activity renders a primary Gantt bar", async () => {
      const missing = await evalAt(page, `(() => {
        const ids = ${JSON.stringify(completedRecords().map((item) => item.id))};
        const missing = [];
        for (const id of ids) {
          const row = document.querySelector('#cp-gantt [data-gantt-activity-id="' + id + '"]');
          if (!row || !row.querySelector('.cp-gantt-bar[data-gantt-bar-primary="true"]')) missing.push(id);
        }
        return missing;
      })()`);
      assert(missing.length === 0, `${missing.length} completed activities have no primary bar: ${JSON.stringify(missing.slice(0, 5))}`);
      return { completed: completedRecords().length, missing_bars: missing.length };
    });

    await scenario("04", "the reported activities show their recorded actuals in the details pane", async () => {
      const observed = [];
      for (const activityId of reported) {
        const row = expected.completed[activityId];
        assert(row, `expected.json has no record for ${activityId}`);
        const clicked = await evalAt(page, `(() => {
          const row = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
            .find((item) => item.dataset.activityId === ${JSON.stringify(activityId)});
          if (!row) return false;
          row.click();
          return true;
        })()`);
        assert(clicked, `${activityId} is not in the rendered grid`);
        const mounted = await waitAt(
          page,
          `(() => {
            const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
            const text = (panel?.textContent || "").replace(/\\u200f|\\u200e/g, "");
            return text.includes(${JSON.stringify(row[0])}) && text.includes(${JSON.stringify(row[1])});
          })()`, `details status panel for ${activityId}`, 60000,
        ).catch(() => false);
        const state = mounted === true ? null : await evalAt(page, `(() => {
          const tab = document.querySelector('#cp-details [data-detail-tab="status"]');
          tab?.click();
          return {
            detailSurface: document.querySelector("#cp-details")?.getAttribute("data-bottom-surface") ?? null,
            tabButtons: [...document.querySelectorAll("#cp-details [data-detail-tab]")]
              .map((button) => button.getAttribute("data-detail-tab")),
            panels: [...document.querySelectorAll("#cp-details [data-detail-panel]")]
              .map((node) => node.getAttribute("data-detail-panel")),
            selectedRows: document.querySelectorAll("#cp-activity-grid tbody tr.is-selected").length,
            detailsHead: (document.querySelector("#cp-details")?.textContent || "").slice(0, 240),
          };
        })()`);
        const pane = state
          ? await waitAt(
              page,
              `(() => {
                const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
                const text = (panel?.textContent || "").replace(/\\u200f|\\u200e/g, "");
                if (!text.includes(${JSON.stringify(row[0])}) || !text.includes(${JSON.stringify(row[1])})) return null;
                return { tabs: [...document.querySelectorAll("#cp-details [data-detail-tab]")]
                  .map((button) => button.getAttribute("data-detail-tab")), text: text.slice(0, 400) };
              })()`, `details actuals for ${activityId} after a status-tab click`, 60000,
            ).catch((error) => {
              throw new Error(`${activityId}: details pane never showed ${row[0]} / ${row[1]} (${error.message}) ${JSON.stringify(state)}`);
            })
          : await evalAt(page, `(() => {
              const panel = document.querySelector('#cp-details [data-detail-panel="status"]');
              return {
                tabs: [...document.querySelectorAll("#cp-details [data-detail-tab]")]
                  .map((button) => button.getAttribute("data-detail-tab")),
                text: (panel?.textContent || "").replace(/\\u200f|\\u200e/g, "").slice(0, 400),
              };
            })()`);
        observed.push({ activityId, recorded: row, tabs: pane.tabs, detailText: pane.text.slice(0, 200) });
        const bar = await evalAt(page, `(() => {
          const bar = document.querySelector(${JSON.stringify(primaryBar(activityId))});
          if (!bar) return null;
          const rect = bar.getBoundingClientRect();
          return { left: Math.round(rect.left), width: Math.round(rect.width), top: Math.round(rect.top), title: bar.getAttribute("title") };
        })()`);
        assert(bar, `${activityId}: no primary Gantt bar rendered`);
        observed[observed.length - 1].bar = bar;
      }
      return { activities: observed };
    });

    await scenario("05", "the rendered Gantt is captured for the reported activities", async () => {
      await evalAt(page, `(() => {
        const row = document.querySelector(${JSON.stringify(ganttRow(reported[0]))});
        row?.scrollIntoView({ block: "center" });
        return Boolean(row);
      })()`);
      await sleep(400);
      await capture(page, `gantt-${projectId}-full`);
      const state = await evalAt(page, `(() => ({
        bars: document.querySelectorAll('#cp-gantt .cp-gantt-bar[data-gantt-bar-primary="true"]').length,
        rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
      }))()`);
      return state;
    });
  } finally {
    writeReport();
    page?.cdp.close();
    chrome.cdp.close();
    await chrome.stop?.();
  }

  const failed = scenarios.filter((entry) => entry.status === "fail").length;
  log(`\nBROWSER_GANTT_WITNESS[${label}] scenarios=${scenarios.length} failed=${failed} render=${report.renderLatencyMs}ms`);
  log(`evidence=${join(evidenceDir, `gantt-completed-actual-dates-${label}.json`)}`);
  if (failed) process.exitCode = 1;
}

main().catch((error) => {
  log(`FATAL ${error && error.stack ? error.stack : error}`);
  writeFileSync(join(outDir, "fatal.txt"), String(error && error.stack ? error.stack : error));
  process.exitCode = 1;
});
