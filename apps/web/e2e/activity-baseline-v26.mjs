#!/usr/bin/env node
/**
 * Gantt baseline-window acceptance (Priority 6).
 *
 * Verifies that the stored baseline of the open project is read through the
 * existing authoritative comparison endpoint, projected into the baseline
 * cells, drawn as baseline bars aligned with their activity rows, shown in the
 * status bar and Summary dates, and that the Layout Options toggle persists
 * with the saved layout. No baseline window is ever derived in the browser.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4198 \
 *   node e2e/activity-baseline-v26.mjs
 *
 * CB-53: the run records scenarios. This walk is one straight line, so a failure at the Summary panel used to
 * discard the toggle persistence and the wide-viewport measurements with it, and docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs
 * refused the artifact outright because it carried no scenarios at all (scenarios_missing_or_not_array;
 * status_absent) - which is how a VERIFIED register row came to describe a run the CI gate cannot read. Each
 * block is now one recorded scenario; a block whose own reference measurement never completed says so in its
 * failure text rather than throwing a TypeError. Every assertion is the assertion that was already there,
 * unchanged, and the first failure is still rethrown so the process still exits non-zero.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage, startManagedRuntime } from "./preview-e2e.mjs";

// CB-53: with no CUBI_PREVIEW_URL the run boots its own isolated managed runtime instead of attaching to a
// magic port nobody listens on in CI (the attach-or-boot idiom the CI-witnessed harnesses already use).
let baseUrl = process.env.CUBI_PREVIEW_URL ? process.env.CUBI_PREVIEW_URL.replace(/\/$/, "") : "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-14";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "activity-baseline-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `activity-baseline-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT_ID = "preview-rps-01";

/* The browser must be released on the failure path too: chrome.stop() used to sit at the end of main(),
   so a WAIT_TIMEOUT left Chrome and the CDP socket open and the spec ran until the runner cap (exit 124
   in docs/qa/tools/v26-help-parity-audit/logs/localewave7-activity-baseline-v26.log) instead of reporting. */
const harness = { chrome: null, page: null };
const BASELINE_ID = "BL-E2E-P6";
const BASELINE_NAME = "E2E primary baseline";

const scenarios = [];
const scenarioErrors = [];

const report = {
  contract: "cubi-activity-baseline-v26.v1",
  url: baseUrl,
  testedCodeSha,
  gitHead: gitHead(),
  capturedAt: new Date().toISOString(),
  before: null,
  capture: null,
  afterReload: null,
  details: null,
  toggle: null,
  screenshots: [],
  scenarios,
  exceptions: [],
  consoleErrors: [],
  apiFailures: [],
};

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

/**
 * One recorded scenario in the shape the verdict gate judges: { id, name, status, at, details }. The block's
 * own asserts throw inside `body`; the failure is recorded, kept for the end of main(), and the walk carries on
 * to the blocks that do not depend on it.
 */
async function scenario(id, name, body, details = {}) {
  const at = new Date().toISOString();
  try {
    const observed = await body();
    scenarios.push({ id, name, status: "pass", at, details: { ...details, ...(observed ?? {}) } });
    log(`PASS ${id}`);
    return true;
  } catch (error) {
    const message = String(error && error.message ? error.message : error);
    scenarios.push({ id, name, status: "fail", at, error: message, details });
    scenarioErrors.push(error);
    log(`FAIL ${id}: ${message}`);
    return false;
  }
}

function step(name) {
  if (process.env.CUBI_E2E_TRACE === "1") console.error(`[step] ${name}`);
}

async function captureState(page, name) {
  await page.screenshot(`activity-baseline-v26/${name}.png`);
  copyFileSync(join(outDir, `${name}.png`), join(evidenceDir, `${name}.png`));
  report.screenshots.push(`${name}.png`);
}

async function openProject(page) {
  step("navigate login");
  // The demo session cookie survives navigations. On a repeat visit the login
  // page shows the signed-in variant without role buttons, so only pick a role
  // when the persona cards are actually rendered.
  //
  // The role has to be an Engineering one: POST /preview/login with role=admin answers
  // 303 → /workbench/, where no [data-project-id] card is ever painted, so the waits below could not be
  // satisfied (localewave8: WAIT_TIMEOUT: project selection). Verified against the local preview with a
  // cookie jar: role=admin → redirect_url http://127.0.0.1:4700/workbench/, role=planner → the /app shell
  // with the project cards. planner is the write role the other Engineering specs use for baselines.
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fproject%3D${PROJECT_ID}%26view%3Dlive`, null, "login");
  const needsLogin = await page.evaluate(`Boolean(document.querySelector('button[name="role"][value="planner"]'))`);
  if (!needsLogin) {
    /* A live session goes straight to the workspace: /app?view=live re-opens the current project and
       never paints the project cards, so the selector wait below could not be satisfied
       (WAIT_TIMEOUT: project selection). The canonical engineering deep link carries the project,
       which is exactly the state the rest of the spec needs. */
    step("session exists, open project directly");
    await page.navigate(`${baseUrl}/app?project=${PROJECT_ID}&view=live`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace");
    // The screenshots are named -en- and the Summary panel is asserted against the English row
    // label "Baseline"; the preview defaults to Persian, so the locale has to be pinned here.
    await pinWorkspaceLanguage(page, "en");
    step("project ready");
    return;
  }
  step("choose planner role");
  await page.click('button[name="role"][value="planner"]');
  step("wait project selection");
  await page.waitForSelector(`[data-project-id="${PROJECT_ID}"]`, "project selection");
  step("click project");
  await page.click(`[data-project-id="${PROJECT_ID}"]`);
  step("wait activity rows");
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await pinWorkspaceLanguage(page, "en");
  await sleep(1600);
  step("project ready");
}

function geometry(page) {
  return page.evaluate(`(() => {
    const bars = [...document.querySelectorAll('#cp-gantt [data-gantt-bar-kind="baseline"]')].map((bar) => {
      const row = bar.closest('[data-gantt-activity-id]');
      return {
        activityId: row?.dataset.ganttActivityId ?? null,
        left: Number.parseFloat(bar.style.left),
        width: Number.parseFloat(bar.style.width),
        top: Number.parseFloat(bar.style.top),
        height: Number.parseFloat(bar.style.height),
        row: bar.dataset.ganttBarRow,
        shape: bar.dataset.ganttBarShape,
        rowHeight: row ? Number.parseFloat(getComputedStyle(row).height) : null,
      };
    });
    const primary = [...document.querySelectorAll('#cp-gantt [data-gantt-bar-primary="true"]')].map((bar) => ({
      activityId: bar.closest('[data-gantt-activity-id]')?.dataset.ganttActivityId ?? null,
      kind: bar.dataset.ganttBarKind,
    }));
    const status = document.querySelector('[data-chrome-baseline]')?.textContent?.trim()
      ?? document.querySelector('.cp-statusbar')?.textContent ?? "";
    const toggle = document.querySelector('[data-layout-baseline]');
    return {
      bars,
      current: primary,
      status,
      toggle: toggle ? { disabled: toggle.disabled, checked: toggle.checked } : null,
    };
  })()`);
}

/* The stored baseline reaches the chart asynchronously after the first paint:
   main.ts:5039 fires loadActiveProjectBaseline on project open, which needs two
   round trips (GET /p6/baselines, then GET /p6/baselines/{id}/activities) before
   applyBaselineDateFacts (workspace-model.ts:1007) projects the stored windows into
   the cells the Gantt draws (workspace-view.ts:5733). Reading the geometry once, on the
   row-selector wait, measured an un-rendered chart: localewave11 reported "the Gantt did
   not draw the stored baseline bars" with toggle.disabled=true, while the same baseline
   paints all 13 bars when the load is allowed to finish (e2e/probe-baseline-bars.mjs).
   The poll waits for the documented end state; the assertions below still check it
   strictly, so a product regression still fails - only the race is removed. */
async function settledGeometry(page, predicate, label, budgetMs = 15000) {
  const deadline = Date.now() + budgetMs;
  let state = await geometry(page);
  let waited = 0;
  while (Date.now() < deadline && !predicate(state)) {
    await sleep(400);
    waited += 400;
    state = await geometry(page);
  }
  if (process.env.CUBI_E2E_TRACE === "1") {
    console.error(`[settle] ${label}: ${waited}ms bars=${state.bars.length} disabled=${state.toggle?.disabled}`);
  }
  return { state, waited };
}

async function main() {
  const finish = (outcome) => {
    report.scenarios = scenarios;
    report.passed = scenarios.filter((s) => s.status === "pass").length;
    report.failed = scenarios.length - report.passed;
    report.status = outcome ?? (report.failed === 0 && scenarioErrors.length === 0 ? "passed" : "failed");
    report.finishedAt = new Date().toISOString();
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "report.json"), json);
    writeFileSync(join(evidenceDir, "activity-baseline-v26.json"), json);
  };

  // Values one block hands to the next. Each dependent block names the missing
  // reference instead of dereferencing undefined.
  let compared = null;
  let runtime = null;
  let chrome = null;
  let page = null;

  try {
    // Boot-or-attach, inside the recorded region: with no CUBI_PREVIEW_URL the run starts its own isolated
    // managed runtime, because line5-browser-witness.yml exports neither a URL nor a server and a harness
    // pinned to a magic port fails every scenario on `preview health` there — a precondition red, not a
    // witness. The same idiom the CI-witnessed harnesses already use.
    if (!baseUrl) {
      runtime = await startManagedRuntime();
      baseUrl = runtime.baseUrl;
      report.url = baseUrl;
      report.managed_runtime = true;
    }
    await waitForHttp(`${baseUrl}/preview/health`, 20000);
    chrome = await launchChrome();
    page = new Page(chrome.cdp);
    harness.chrome = chrome;
    harness.page = page;
    await page.initialize();
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      report.exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      report.consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const url = params.response?.url ?? "";
      if (url.includes("/api/") && params.response.status >= 500) {
        report.apiFailures.push({ url, status: params.response.status });
      }
    });

    await scenario("viewport-attached", "the browser is attached at the report viewport before any geometry is read", async () => {
      // This used to be a bare statement above the try, where a CDP refusal threw out of main() and left an
      // artifact recording no scenario at all. Same call, now a named step.
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
      return { viewport: "1366x768" };
    });

    await scenario("fresh-project-has-no-baseline", "a project with no stored baseline draws no baseline bars", async () => {
      await openProject(page);
      report.before = await geometry(page);
      assert(report.before.status.includes("—"), `a fresh project should show no baseline, got ${report.before.status}`);
      assert(report.before.toggle?.disabled === true, "baseline bars must stay disabled before a baseline window is loaded");
      assert(report.before.bars.length === 0, "no baseline bar may be drawn without a stored baseline");
      return { status: report.before.status, bars: report.before.bars.length, toggle: report.before.toggle };
    });

    await scenario("baseline-capture", "capturing the open schedule stores activity windows through the documented endpoint", async () => {
      // Capture the open schedule into a real PRIMARY baseline through the
      // existing capture endpoint; the dates come from the stored snapshot.
      const capture = await page.evaluate(`(async () => {
        const list = await (await fetch("/api/projects")).json();
        const project = (list.projects || []).find((item) => item.project_id === ${JSON.stringify(PROJECT_ID)});
        if (!project) return { error: "PROJECT_NOT_LISTED" };
        const response = await fetch("/api/projects/${PROJECT_ID}/p6/baselines/capture", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contract_version: "p6-baseline-capture-api.v1",
            expected_revision: project.revision,
            baseline_id: ${JSON.stringify(BASELINE_ID)},
            name: ${JSON.stringify(BASELINE_NAME)},
            baseline_type: "PRIMARY",
            currency: "USD",
          }),
        });
        return { status: response.status, body: await response.json().catch(() => null) };
      })()`, { awaitPromise: true });
      report.capture = capture;
      assert(capture?.status === 201 || capture?.status === 200, `baseline capture failed: ${JSON.stringify(capture)}`);
      const counts = capture.body?.counts ?? {};
      assert(Number(counts.activities) > 0, "the captured baseline must store activity windows");
      report.capture = { status: capture.status, baselineId: capture.body?.baseline?.baseline_id, counts };
      return { status: capture.status, baselineId: capture.body?.baseline?.baseline_id, activities: Number(counts.activities) };
    });

    await scenario("baseline-read-contract", "the stored windows come back through the authoritative baseline activity contract", async () => {
      // Read the stored windows through the same read contract the Gantt loader
      // uses, so the rendered bars can be compared with authoritative dates.
      compared = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/${PROJECT_ID}/p6/baselines/${BASELINE_ID}/activities");
        const body = await response.json().catch(() => null);
        return {
          status: response.status,
          code: body?.code ?? null,
          contract: body?.contract_version ?? null,
          kind: body?.kind ?? null,
          rows: (body?.activities || [])
            .filter((row) => row?.planned_start && row?.planned_finish)
            .map((row) => ({ activityId: row.activity_id, start: row.planned_start, finish: row.planned_finish })),
        };
      })()`, { awaitPromise: true });
      assert(compared.status === 200, `baseline read failed: ${compared.status} ${compared.code ?? ""}`);
      assert(compared.contract === "p6-baseline-activity-api.v1", `unexpected baseline activity contract: ${compared.contract}`);
      assert(compared.kind === "p6_baseline_activity_list", `unexpected baseline activity kind: ${compared.kind}`);
      assert(compared.rows.length > 0, "the captured baseline must return stored windows");
      report.compare = { status: compared.status, rows: compared.rows.length };
      return { status: compared.status, contract: compared.contract, kind: compared.kind, rows: compared.rows.length };
    });

    await scenario("bars-after-reload", "reopening the project draws one aligned baseline bar per stored window", async () => {
      assert(compared, "the baseline read never completed, so the drawn bars have nothing to be compared with");
      // Reopen the project so the Gantt loader reads the new baseline on open.
      await openProject(page);
      const reloaded = await settledGeometry(
        page,
        (state) => state.bars.length === compared.rows.length && state.toggle?.disabled === false,
        "baseline bars after capture",
      );
      report.afterReload = reloaded.state;
      report.baselineLoadWaitMs = reloaded.waited;
      assert(report.afterReload.bars.length > 0, "the Gantt did not draw the stored baseline bars");
      assert(report.afterReload.bars.length === compared.rows.length, `expected ${compared.rows.length} baseline bars, got ${report.afterReload.bars.length}`);
      assert(report.afterReload.status.includes(BASELINE_NAME), `status bar does not name the current baseline: ${report.afterReload.status}`);
      assert(report.afterReload.toggle?.disabled === false && report.afterReload.toggle?.checked === true, "baseline bars must be available and visible once stored dates exist");
      const primaryActivities = new Set(report.afterReload.current.map((bar) => bar.activityId));
      for (const bar of report.afterReload.bars) {
        assert(Number.isFinite(bar.left) && bar.width > 0, `baseline bar ${bar.activityId} has no date geometry`);
        assert(bar.row === "3", `baseline bar ${bar.activityId} must use the documented third row, got ${bar.row}`);
        assert(primaryActivities.has(bar.activityId), `baseline bar ${bar.activityId} has no primary bar in its activity row`);
        assert(Number.isFinite(bar.top) && Number.isFinite(bar.height) && bar.height >= 2, `baseline bar ${bar.activityId} has no visible height`);
        assert(bar.top >= 0 && bar.top + bar.height <= (bar.rowHeight ?? 0) + 0.5, `baseline bar ${bar.activityId} is drawn outside its activity row`);
      }
      await captureState(page, "baseline-bars-en-1366");
      return {
        bars: report.afterReload.bars.length,
        storedWindows: compared.rows.length,
        waitMs: reloaded.waited,
        status: report.afterReload.status,
        rowOfEveryBar: [...new Set(report.afterReload.bars.map((bar) => bar.row))],
      };
    });

    await scenario("summary-baseline-window", "Summary > Display Dates shows the stored window of the selected activity", async () => {
      assert(compared, "the baseline read never completed, so the Summary row has no stored window to match");
      assert(report.afterReload, "the bars were never measured after reload, so there is no subject activity to select");
      // Summary > Display Dates must show the stored baseline window for the row.
      // Select an activity that actually has a stored baseline window instead of
      // the first grid row, which may be a summary row without a baseline fact.
      const subject = report.afterReload.bars[0];
      await page.evaluate(`(() => { document.querySelector('#cp-activity-grid tbody tr[data-activity-id="${subject.activityId}"]')?.click(); return true; })()`);
      await page.waitForSelector('#cp-details [data-detail-tab="summary"]', "summary tab");
      await sleep(500);
      await page.evaluate(`(() => { document.querySelector('#cp-details [data-detail-tab="summary"]')?.click(); return true; })()`);
      await sleep(400);
      await page.evaluate(`(() => { document.querySelector('#cp-details [data-summary-view="dates"]')?.click(); return true; })()`);
      await sleep(300);
      report.details = await page.evaluate(`(() => {
        const panel = document.querySelector('#cp-details [data-summary-panel="dates"]');
        const rows = [...(panel?.querySelectorAll("tbody tr") ?? [])].map((row) => [...row.querySelectorAll("td")].map((cell) => cell.textContent?.trim() ?? ""));
        return { rows, text: panel?.innerText ?? "" };
      })()`);
      const baselineRow = report.details.rows.find((row) => row[0] === "Baseline");
      assert(baselineRow, "the Summary dates panel has no Baseline row");
      const subjectWindow = compared.rows.find((row) => row.activityId === subject.activityId);
      assert(subjectWindow, `no stored window for the selected activity ${subject.activityId}`);
      assert(baselineRow[1] === subjectWindow.start && baselineRow[2] === subjectWindow.finish, `Summary baseline window ${JSON.stringify(baselineRow)} does not match the stored window ${JSON.stringify(subjectWindow)}`);
      await captureState(page, "baseline-summary-en-1366");
      return { activityId: subject.activityId, painted: [baselineRow[1], baselineRow[2]], stored: [subjectWindow.start, subjectWindow.finish] };
    });

    await scenario("toggle-hides-bars", "Layout Options hides the baseline bars when its toggle is cleared", async () => {
      // Layout Options owns the same presentation block: hide, reload, confirm the
      // saved layout keeps the baseline bars hidden, then restore them.
      await page.evaluate(`(() => document.querySelector("[data-layout-options-open]")?.click())()`);
      await page.waitForSelector("[data-layout-options-dialog][open]", "layout options");
      await page.evaluate(`(() => {
        const toggle = document.querySelector("[data-layout-baseline]");
        toggle.checked = false;
        toggle.dispatchEvent(new Event("change", { bubbles: true }));
        return true;
      })()`);
      await sleep(1200);
      const hidden = await geometry(page);
      report.toggle = { hiddenBars: hidden.bars.length, toggle: hidden.toggle };
      assert(hidden.bars.length === 0, "unchecking baseline bars left baseline bars on the chart");
      return { hiddenBars: hidden.bars.length, toggle: hidden.toggle };
    });

    await scenario("toggle-persists-through-reload", "the saved layout keeps the baseline bars hidden across a reopen", async () => {
      await openProject(page);
      step("project reopened after save");
      /* Wait until the stored baseline is loaded again (the toggle becomes available only
         once the server windows reach the cells), then check the saved layout kept it hidden.
         Asserting zero bars on an unloaded chart would pass for the wrong reason. */
      const afterToggleReloadSettle = await settledGeometry(
        page,
        (state) => state.toggle?.disabled === false,
        "baseline facts with bars hidden",
      );
      const afterToggleReload = afterToggleReloadSettle.state;
      step("geometry after toggle reload");
      report.toggle.afterReloadBars = afterToggleReload.bars.length;
      report.toggle.afterReloadWaitMs = afterToggleReloadSettle.waited;
      assert(afterToggleReload.toggle?.disabled === false, `the saved layout lost the stored baseline: ${JSON.stringify(afterToggleReload.toggle)}`);
      assert(afterToggleReload.bars.length === 0, "the saved layout did not keep baseline bars hidden after reload");

      // The toggle only exists inside the open dialog; reopen it to read the
      // presentation restored from the saved layout and then turn bars back on.
      step("opening layout options");
      await page.evaluate(`(() => document.querySelector("[data-layout-options-open]")?.click())()`);
      step("clicked layout options");
      await page.waitForSelector("[data-layout-options-dialog][open]", "layout options reopen");
      step("layout options open");
      const restoredToggle = await page.evaluate(`(() => {
        const toggle = document.querySelector("[data-layout-baseline]");
        return toggle ? { checked: toggle.checked, disabled: toggle.disabled } : null;
      })()`);
      report.toggle.afterReloadChecked = restoredToggle?.checked;
      assert(restoredToggle?.checked === false, "Layout Options did not restore the saved baseline toggle");
      await page.evaluate(`(() => {
        const toggle = document.querySelector("[data-layout-baseline]");
        toggle.checked = true;
        toggle.dispatchEvent(new Event("change", { bubbles: true }));
        return true;
      })()`);
      await page.evaluate(`(() => { document.querySelector("[data-layout-options-close]")?.click(); return true; })()`);
      await sleep(1200);
      return {
        afterReloadBars: afterToggleReload.bars.length,
        waitMs: afterToggleReloadSettle.waited,
        restoredToggleChecked: restoredToggle?.checked,
      };
    });

    await scenario("toggle-restores-bars", "turning the saved toggle back on redraws every stored baseline bar", async () => {
      assert(report.afterReload, "the bars were never measured after reload, so the restore has no count to match");
      const restoredSettle = await settledGeometry(
        page,
        (state) => state.bars.length === report.afterReload.bars.length,
        "baseline bars after restoring the toggle",
      );
      const restored = restoredSettle.state;
      assert(restored.bars.length === report.afterReload.bars.length, "restoring the toggle did not redraw the stored baseline bars");
      await captureState(page, "baseline-restored-en-1366");
      return { bars: restored.bars.length, expected: report.afterReload.bars.length, waitMs: restoredSettle.waited };
    });

    await scenario("bars-survive-a-wider-pane", "the baseline bars and the Gantt scroll survive 1920x1080", async () => {
      assert(report.afterReload, "the bars were never measured after reload, so the wide pane has no count to match");
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
      await sleep(600);
      const wide = await page.evaluate(`(() => {
        const section = document.querySelector("#cp-gantt");
        return {
          bars: document.querySelectorAll('#cp-gantt [data-gantt-bar-kind="baseline"]').length,
          overflow: section ? section.scrollWidth - section.clientWidth : null,
        };
      })()`);
      report.wide = wide;
      assert(wide.bars === report.afterReload.bars.length, "baseline bars disappeared at 1920x1080");
      assert(wide.overflow !== null && wide.overflow <= 1, `Gantt overflows at 1920x1080: ${wide.overflow}px`);
      await captureState(page, "baseline-bars-en-1920");
      return { bars: wide.bars, overflow: wide.overflow };
    });

    await scenario("clean-runtime", "the baseline walk raised no exception, console error or HTTP 5xx", () => {
      report.exceptions = report.exceptions.filter(Boolean);
      assert(report.exceptions.length === 0, `browser exceptions: ${report.exceptions.join(" | ")}`);
      assert(report.consoleErrors.length === 0, `console errors: ${report.consoleErrors.join(" | ")}`);
      assert(report.apiFailures.length === 0, `API 5xx: ${JSON.stringify(report.apiFailures)}`);
      return { exceptions: report.exceptions.length, consoleErrors: report.consoleErrors.length, apiFailures: report.apiFailures.length };
    });

    finish();
    if (scenarioErrors.length) throw scenarioErrors[0];
    log(`\nPASS ${scenarios.length} scenarios at ${testedCodeSha}`);
    console.log(JSON.stringify(report, null, 2));
    await chrome.stop();
  } catch (error) {
    if (!report.finishedAt) finish("failed");
    if (!report.error) report.error = error instanceof Error ? error.message : String(error);
    try {
      const json = JSON.stringify(report, null, 2);
      writeFileSync(join(outDir, "report.json"), json);
      writeFileSync(join(evidenceDir, "activity-baseline-v26.json"), json);
    } catch { /* best effort */ }
    throw error;
  } finally {
    try {
      harness.page?.cdp?.close();
      harness.chrome?.cdp?.close();
      await harness.chrome?.stop?.();
    } catch {
      // The run is already failing; cleanup must not hide the real error.
    }
    try {
      if (runtime) await runtime.stop();
    } catch {
      // Same reason: a cleanup failure must not replace the recorded verdict.
    }
  }
}

main().catch(async (error) => {
  // A failure before main()'s own try (the viewport override, for instance) still has to leave a readable
  // artifact behind, or the CI verdict gate reports "the harness never reached its report step" instead of the
  // reason. Same publisher the success path uses.
  try {
    report.scenarios = scenarios;
    report.passed = scenarios.filter((s) => s.status === "pass").length;
    report.failed = scenarios.length - report.passed;
    report.status = "failed";
    if (!report.finishedAt) report.finishedAt = new Date().toISOString();
    if (!report.error) report.error = error instanceof Error ? error.message : String(error);
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "report.json"), json);
    writeFileSync(join(evidenceDir, "activity-baseline-v26.json"), json);
  } catch { /* best effort */ }
  console.error(error);
  process.exitCode = 1;
});
