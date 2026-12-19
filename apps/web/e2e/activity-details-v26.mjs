#!/usr/bin/env node
/**
 * Activity Details (Priority Zero) acceptance.
 *
 * Verifies that the live bottom pane exposes the sixteen required Version 26
 * tabs plus the CUBI calendar tab, that every data tab issues its authoritative
 * read and distinguishes loading / empty / error from real rows, and that the
 * Customize Tabs display set survives a reload.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4193 \
 *   node e2e/activity-details-v26.mjs
 *
 * CB-53: the run records scenarios. Seven data tabs, the two permission probes and the three write tabs are
 * independent measurements, but they used to share one throw: a failure on the first data tab discarded the
 * other six, both race probes and every write, and docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs
 * refused the artifact outright because it carried no scenarios (scenarios_missing_or_not_array; status_absent).
 * Each block is now one recorded scenario, so the artifact names what failed. Every assertion is the assertion
 * that was already there, unchanged, and the first failure is still surfaced so the process still exits 1.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage, startManagedRuntime } from "./preview-e2e.mjs";

// CB-53: with no CUBI_PREVIEW_URL the run boots its own isolated managed runtime instead of attaching to a
// magic port nobody listens on in CI (the attach-or-boot idiom the CI-witnessed harnesses already use).
let baseUrl = process.env.CUBI_PREVIEW_URL ? process.env.CUBI_PREVIEW_URL.replace(/\/$/, "") : "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-13";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
// The managed Vercel preview serves requests from an ephemeral database
// snapshot, so a POST can land on a different instance than the following GET.
// `deployed-ephemeral` records that observed limitation instead of failing the
// run; the strict default still requires authoritative write read-back.
const persistenceMode = process.env.CUBI_PERSISTENCE_MODE || "strict";
const ephemeralPersistence = persistenceMode === "deployed-ephemeral";
const outDir = join(artifactsDir, "activity-details-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `activity-details-tabs-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const REQUIRED_TABS = [
  "general", "status", "resources", "predecessors", "successors", "relationships",
  "codes", "notebook", "steps", "wps-docs", "expenses", "issues", "risks",
  "summary", "udfs", "update-history",
];
const DATA_TABS = ["resources", "expenses", "issues", "risks", "steps", "udfs", "update-history"];

const scenarios = [];
const scenarioErrors = [];

const report = {
  contract: "cubi-activity-details-tabs-v26.v1",
  url: baseUrl,
  testedCodeSha,
  gitHead: gitHead(),
  capturedAt: new Date().toISOString(),
  tabs: [],
  data: {},
  writes: {},
  persistenceMode,
  customize: null,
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
 * own asserts throw inside `body`; the failure is recorded, and the walk continues with the blocks that do not
 * depend on it.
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

async function captureState(page, name) {
  await page.screenshot(`activity-details-v26/${name}.png`);
  copyFileSync(join(outDir, `${name}.png`), join(evidenceDir, `${name}.png`));
  report.screenshots.push(`${name}.png`);
}

async function poll(page, expression, timeout = 15000) {
  const started = Date.now();
  while (Date.now() - started < timeout) {
    if (await page.evaluate(expression)) return true;
    await sleep(250);
  }
  return false;
}

async function submitWriteForm(page, tab, values) {
  const outcome = await page.evaluate(`(() => {
    const form = document.querySelector('#cp-details [data-details-form="${tab}"]');
    if (!form) return { error: "form missing" };
    const values = ${JSON.stringify(values)};
    for (const [name, value] of Object.entries(values)) {
      const field = form.querySelector('[name="' + name + '"]');
      if (!field) return { error: "field missing: " + name };
      field.value = value;
      field.dispatchEvent(new Event("input", { bubbles: true }));
      field.dispatchEvent(new Event("change", { bubbles: true }));
    }
    const submit = form.querySelector('button[type="submit"]');
    if (!submit) return { error: "submit missing" };
    submit.click();
    return { submitted: true };
  })()`);
  assert(outcome?.submitted, `${tab} write form could not be submitted: ${JSON.stringify(outcome)}`);
  const settled = await poll(page, `(() => {
    const form = document.querySelector('#cp-details [data-details-form="${tab}"]');
    const slot = form?.querySelector("[data-details-form-message]");
    return Boolean(slot && (slot.dataset.state === "ok" || slot.dataset.state === "error"));
  })()`);
  const state = await page.evaluate(`(() => {
    const form = document.querySelector('#cp-details [data-details-form="${tab}"]');
    const slot = form?.querySelector("[data-details-form-message]");
    return { state: slot?.dataset.state ?? null, text: slot?.textContent ?? "" };
  })()`);
  assert(settled, `${tab} write did not settle: ${JSON.stringify(state)}`);
  assert(state.state === "ok", `${tab} write failed: ${state.text}`);
  return state;
}

// Anything thrown before main()'s own try — waitForHttp, launchChrome, the device-metrics override — used to
// leave no artifact behind at all, so the CI verdict gate could only answer "no witness report" instead of a
// named scenario. This publishes the same shape finish() publishes, from the outermost handler.
function publishPreTryFailure(error) {
  try {
    report.scenarios = scenarios;
    report.passed = scenarios.filter((s) => s.status === "pass").length;
    report.failed = scenarios.length - report.passed;
    report.status = "failed";
    report.finishedAt = report.finishedAt ?? new Date().toISOString();
    report.failure = report.failure ?? String(error?.message ?? error);
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "report.json"), json);
    writeFileSync(join(evidenceDir, "activity-details-tabs-v26.json"), json);
  } catch { /* the run is already failing */ }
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
    writeFileSync(join(evidenceDir, "activity-details-tabs-v26.json"), json);
  };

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

    await scenario("session-to-details", "the seeded admin session opens an activity and paints the details tabs", async () => {
      // Moved out of the pre-try block: a CDP refusal there threw straight out of main() and published an
      // artifact with zero scenarios, the unreadable shape this unit closes. Same override, now a named step.
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
      await page.click('button[name="role"][value="admin"]');
      await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
      await page.click('[data-project-id="preview-rps-01"]');
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
      await sleep(1600);
      await page.click("#cp-activity-grid tbody tr[data-activity-id]");
      await page.waitForSelector('#cp-details [data-detail-tab="general"]', "details tabs");
      await sleep(1200);
      /* Locale pin: every visible-copy assertion below is written against the English catalog, while the
         preview baseline renders Persian, so the same run could pass or fail on whichever locale the
         profile carried. pinWorkspaceLanguage drives the real control and throws if the product rejects
         the locale, so this cannot turn a failure into a silent skip. */
      await pinWorkspaceLanguage(page, "en");
      const painted = await page.evaluate(`document.querySelectorAll("#cp-details [data-detail-tab]").length`);
      return { paintedTabs: painted };
    });

    await scenario("required-tab-set", "the pane exposes the sixteen required tabs in order with calendar last", async () => {
      report.tabs = await page.evaluate(`(() => [...document.querySelectorAll('#cp-details [data-detail-tab]')].map((tab) => tab.dataset.detailTab))()`);
      assert(report.tabs.length === REQUIRED_TABS.length + 1, `expected ${REQUIRED_TABS.length + 1} tabs, got ${report.tabs.length}`);
      assert(JSON.stringify(report.tabs.slice(0, REQUIRED_TABS.length)) === JSON.stringify(REQUIRED_TABS), "required tab order is wrong");
      assert(report.tabs.at(-1) === "calendar", "calendar tab must stay last");
      return { tabs: report.tabs.length, last: report.tabs.at(-1) };
    });

    for (const tab of DATA_TABS) {
      await scenario(`tab-read-${tab}`, `${tab} issues its authoritative read and distinguishes loading, empty and error from rows`, async () => {
        await page.evaluate(`(() => { const b = document.querySelector('#cp-details [data-detail-tab="${tab}"]'); if (b) b.click(); return Boolean(b); })()`);
        await sleep(900);
        const state = await page.evaluate(`(() => {
          const panel = document.querySelector('#cp-details [data-detail-panel="${tab}"]');
          return {
            text: panel?.innerText ?? "",
            rows: panel?.querySelectorAll("tbody tr").length ?? 0,
            loading: Boolean(panel?.querySelector("[data-details-loading]")),
            error: Boolean(panel?.querySelector(".cp-detail-error")),
            refresh: Boolean(panel?.querySelector("[data-details-refresh]")),
          };
        })()`);
        report.data[tab] = state;
        assert(state.refresh, `${tab} must expose a Reload action`);
        assert(!state.loading, `${tab} should have finished loading`);
        assert(!state.error, `${tab} reported a read error: ${state.text.slice(0, 180)}`);
        return { rows: state.rows, refresh: state.refresh, loading: state.loading, error: state.error };
      });
    }

    await scenario("steps-seeded-rows", "the seeded activity's Steps panel lists its stored steps", async () => {
      assert(Object.keys(report.data).length === DATA_TABS.length, "the data-tab reads never completed, so the steps panel has no baseline to be read against");
      // Populated Steps evidence: the seeded earthworks activity carries three
      // stored step definitions in sequence order.
      await page.evaluate(`(() => { document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A130"]')?.click(); return true; })()`);
      await sleep(1200);
      await page.evaluate(`(() => { document.querySelector('#cp-details [data-detail-tab="steps"]')?.click(); return true; })()`);
      await sleep(900);
      const stepsPanel = await page.evaluate(`(() => {
        const panel = document.querySelector('#cp-details [data-detail-panel="steps"]');
        return { rows: panel?.querySelectorAll("tbody tr").length ?? 0, text: panel?.innerText ?? "", error: Boolean(panel?.querySelector(".cp-detail-error")) };
      })()`);
      report.steps = stepsPanel;
      assert(!stepsPanel.error, `steps read reported an error: ${stepsPanel.text.slice(0, 180)}`);
      assert(stepsPanel.rows >= 3, `expected seeded steps, got ${stepsPanel.rows} rows`);
      assert(stepsPanel.text.includes("Cut and fill"), "seeded step description is missing");
      return { rows: stepsPanel.rows, hasSeedText: stepsPanel.text.includes("Cut and fill") };
    });

    await scenario("unauthorized-read", "a denied read renders the permission state, not the raw transport code, and recovers", async () => {
      // Unauthorized: a denied read must name the permission problem instead of
      // printing the raw transport code as if the service had failed.
      await page.evaluate(`(() => {
        window.__cubiFetchBeforeDenied = window.fetch;
        window.fetch = async (input, init) => {
          const url = typeof input === "string" ? input : input instanceof URL ? input.href : String(input?.url ?? input);
          if (url.includes("/cost/expenses")) {
            return new Response(JSON.stringify({ code: "AUTHORIZATION_DENIED", retryable: false }), {
              status: 403,
              headers: { "Content-Type": "application/json" },
            });
          }
          return window.__cubiFetchBeforeDenied(input, init);
        };
        return true;
      })()`);
      await page.evaluate(`(() => {
        document.querySelector('#cp-details [data-detail-tab="expenses"]')?.click();
        return true;
      })()`);
      await sleep(400);
      await page.evaluate(`(() => {
        document.querySelector('#cp-details [data-details-refresh="expenses"]')?.click();
        return true;
      })()`);
      assert(
        await poll(page, `Boolean(document.querySelector('#cp-details [data-details-unauthorized]'))`, 8000),
        `a denied read did not render the unauthorized state: ${JSON.stringify(await page.evaluate(`(() => {
          const panel = document.querySelector('#cp-details [data-detail-panel="expenses"]');
          return {
            active: document.querySelector("#cp-details [data-detail-tab].is-active")?.dataset.detailTab ?? "",
            tab: document.querySelector('#cp-details [data-detail-tab="expenses"]')?.className ?? "missing",
            text: panel?.innerText?.slice(0, 300) ?? "",
            error: panel?.querySelector(".cp-detail-error")?.textContent ?? "",
          };
        })()`))}`,
      );
      const denied = await page.evaluate(`(() => {
        const panel = document.querySelector('#cp-details [data-detail-panel="expenses"]');
        return { text: panel?.innerText ?? "", code: panel?.innerText.includes("AUTHORIZATION_DENIED") ?? false };
      })()`);
      report.unauthorized = denied;
      assert(denied.text.includes("do not have permission"), `unauthorized text was ${denied.text.slice(0, 180)}`);
      assert(!denied.code, "the unauthorized state leaked the raw transport code");
      await captureState(page, "details-unauthorized-en-1366");
      await page.evaluate(`(() => {
        window.fetch = window.__cubiFetchBeforeDenied;
        document.querySelector('#cp-details [data-details-refresh="expenses"]')?.click();
        return true;
      })()`);
      assert(
        await poll(page, `(() => {
          const panel = document.querySelector('#cp-details [data-detail-panel="expenses"]');
          return Boolean(panel) && !panel.querySelector("[data-details-unauthorized]") && !panel.querySelector("[data-details-loading]");
        })()`, 8000),
        "the expenses panel did not recover after the permission probe was removed",
      );
      return { text: denied.text.slice(0, 120), leakedCode: denied.code };
    });

    await scenario("stale-response-suppressed", "switching activity while a slower read is in flight does not paint the previous rows", async () => {
      // Stale response: switching activity while a slower read for the previous
      // activity is still in flight must not paint the previous activity's rows.
      await page.evaluate(`(() => {
        window.__cubiSlowHits = 0;
        window.__cubiFetchBeforeSlow = window.fetch;
        window.fetch = async (input, init) => {
          const url = typeof input === "string" ? input : input instanceof URL ? input.href : String(input?.url ?? input);
          const response = await window.__cubiFetchBeforeSlow(input, init);
          if (url.includes("/p6/activities/A130/steps")) {
            window.__cubiSlowHits += 1;
            await new Promise((resolve) => setTimeout(resolve, 1800));
          }
          return response;
        };
        return true;
      })()`);
      await page.evaluate(`(() => { document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A130"]')?.click(); return true; })()`);
      await sleep(300);
      await page.evaluate(`(() => { document.querySelector('#cp-details [data-detail-tab="steps"]')?.click(); return true; })()`);
      await sleep(400);
      await page.evaluate(`(() => { document.querySelector('#cp-details [data-details-refresh="steps"]')?.click(); return true; })()`);
      await sleep(250);
      await page.evaluate(`(() => { document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A120"]')?.click(); return true; })()`);
      await sleep(2800);
      const stale = await page.evaluate(`(() => {
        const panel = document.querySelector('#cp-details [data-detail-panel="steps"]');
        const selected = document.querySelector('#cp-details .cp-detail-selected')?.textContent?.trim() ?? "";
        return {
          text: panel?.innerText ?? "",
          selected,
          loading: Boolean(panel?.querySelector("[data-details-loading]")),
          slowHits: window.__cubiSlowHits ?? 0,
        };
      })()`);
      report.staleResponse = stale;
      assert(stale.selected === "A120", `stale-response probe selected ${stale.selected}`);
      assert(stale.slowHits >= 1, "the stale-response probe never delayed an A130 read");
      assert(!stale.loading, "the steps panel was still loading after the slow response");
      assert(!stale.text.includes("Cut and fill"), "a stale A130 response painted rows into the A120 panel");
      await captureState(page, "details-stale-response-en-1366");
      await page.evaluate(`(() => { window.fetch = window.__cubiFetchBeforeSlow; return true; })()`);
      return { selected: stale.selected, slowHits: stale.slowHits, loading: stale.loading };
    });

    // Write path: create one authoritative record from each editable tab, then
    // prove the pane reloads the stored rows rather than trusting local state.
    const today = new Date().toISOString().slice(0, 10);
    const WRITES = [
      {
        tab: "resources",
        values: { resourceId: "RPS-CIVIL-CREW", roleId: "", units: "12", plannedCost: "900", currency: "USD", note: "E2E assignment" },
        expect: "RPS-CIVIL-CREW",
      },
      {
        tab: "expenses",
        values: { name: "E2E concrete", category: "material", currency: "USD", plannedCost: "1500", note: "E2E expense" },
        expect: "E2E concrete",
      },
      {
        tab: "issues",
        values: { title: "E2E schedule risk", description: "Created by the Activity Details acceptance run.", issueType: "schedule", status: "open", priority: "high", owner: "e2e-planner", dateIdentified: today, dueDate: "" },
        expect: "E2E schedule risk",
      },
    ];
    for (const write of WRITES) {
      await scenario(`write-${write.tab}`, `a ${write.tab} record written from the pane comes back through the authoritative read`, async () => {
        await page.evaluate(`(() => { document.querySelector('#cp-details [data-detail-tab="${write.tab}"]')?.click(); return true; })()`);
        await sleep(500);
        const settled = await submitWriteForm(page, write.tab, write.values);
        const panel = await page.evaluate(`(() => {
          const panel = document.querySelector('#cp-details [data-detail-panel="${write.tab}"]');
          return { rows: panel?.querySelectorAll("tbody tr").length ?? 0, text: panel?.innerText ?? "" };
        })()`);
        report.writes[write.tab] = { message: settled.text, rows: panel.rows, stored: panel.text.includes(write.expect) };
        if (panel.rows === 0) {
          assert(ephemeralPersistence, `${write.tab} did not show a stored row after saving`);
          report.writes[write.tab].persistenceBlocked = true;
        }
        if (!panel.text.includes(write.expect)) {
          assert(ephemeralPersistence, `${write.tab} did not reload the stored record`);
          report.writes[write.tab].persistenceBlocked = true;
        }
        return { rows: panel.rows, stored: panel.text.includes(write.expect), persistenceMode };
      });
    }

    await scenario("customize-tabs-persists", "Customize Tabs removes the Status tab and the display set survives a reload", async () => {
      // Customize Tabs: hide Status, apply, confirm, reload and confirm again.
      await page.evaluate(`(() => document.querySelector("[data-details-customize-open]")?.click())()`);
      await page.waitForSelector("[data-details-customize-dialog][open]", "customize dialog");
      await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-details-customize-dialog]");
        const choose = [...dialog.querySelectorAll("[data-customize-tab]")].find((item) => item.dataset.customizeTab === "status" && item.dataset.customizeSide === "display");
        choose?.click();
        dialog.querySelector("[data-customize-remove]")?.click();
        return true;
      })()`);
      await page.click("[data-details-customize-ok]");
      await sleep(700);
      const afterApply = await page.evaluate(`(() => [...document.querySelectorAll('#cp-details [data-detail-tab]')].map((tab) => tab.dataset.detailTab))()`);
      assert(!afterApply.includes("status"), "status tab was not removed");
      await page.reload('#cp-details [data-detail-tab="general"]', "reload after customize");
      await sleep(1200);
      const afterReload = await page.evaluate(`(() => [...document.querySelectorAll('#cp-details [data-detail-tab]')].map((tab) => tab.dataset.detailTab))()`);
      report.customize = { afterApply, afterReload, survivedReload: !afterReload.includes("status") };
      if (afterReload.includes("status")) {
        assert(ephemeralPersistence, "customize display set did not survive reload");
        report.customize.persistenceBlocked = true;
      }
      // Restore defaults for the next audit.
      await page.evaluate(`(() => {
        document.querySelector("[data-details-customize-open]")?.click();
        const dialog = document.querySelector("[data-details-customize-dialog]");
        dialog?.querySelector("[data-customize-default]")?.click();
        dialog?.querySelector("[data-details-customize-ok]")?.click();
        return true;
      })()`);
      return { afterApplyCount: afterApply.length, survivedReload: !afterReload.includes("status"), persistenceMode };
    });

    await scenario("clean-runtime", "the details walk raised no exception, console error or HTTP 5xx", () => {
      assert(report.exceptions.length === 0, `browser exceptions: ${report.exceptions.join(" | ")}`);
      assert(report.consoleErrors.length === 0, `console errors: ${report.consoleErrors.join(" | ")}`);
      assert(report.apiFailures.length === 0, `api failures: ${JSON.stringify(report.apiFailures)}`);
      return { exceptions: report.exceptions.length, consoleErrors: report.consoleErrors.length, apiFailures: report.apiFailures.length };
    });

    await scenario("final-screenshot", "the details pane is captured in its restored state", async () => {
      await captureState(page, "details-en-1366");
      return { screenshot: "details-en-1366.png" };
    });

    finish();
    if (scenarioErrors.length) throw scenarioErrors[0];
    log(`\nPASS ${scenarios.length} scenarios at ${testedCodeSha}`);
    process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
    await chrome.stop();
  } catch (error) {
    if (!report.finishedAt) finish("failed");
    if (!report.failure) report.failure = String(error);
    try {
      const json = JSON.stringify(report, null, 2);
      writeFileSync(join(outDir, "report.json"), json);
      writeFileSync(join(evidenceDir, "activity-details-tabs-v26.json"), json);
    } catch { /* the run is already failing */ }
    // The original called process.exit(1) here, which skipped the release of Chrome; setting the code and
    // rethrowing reports the same failure while the finally block still closes the browser.
    process.exitCode = 1;
    throw error;
  } finally {
    try {
      page?.cdp?.close();
      chrome?.cdp?.close();
      await chrome?.stop?.();
    } catch {
      // Cleanup must not hide the real error.
    }
    try {
      if (runtime) await runtime.stop();
    } catch {
      // A cleanup failure must not replace the recorded verdict.
    }
  }
}

main().catch((error) => {
  publishPreTryFailure(error);
  process.stderr.write(`${error?.stack ?? error}\n`);
  process.exitCode = 1;
});
