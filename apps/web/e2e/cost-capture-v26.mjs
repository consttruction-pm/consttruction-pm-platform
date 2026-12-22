#!/usr/bin/env node
/**
 * Browser E2E for Version 26 baseline capture on the Cost Overview window.
 *
 * The page must show only what the server computed: the operator selects a
 * baseline identity, the server captures the latest published schedule
 * snapshot as immutable baseline activities, and the shared earned-value read
 * model measures that stored baseline. The test drives the real local
 * full-stack preview on project preview-rps-01 through headless Chrome; every
 * baseline, expense and earned-value value is read from the real
 * p6-baseline-capture-api.v1, p6-cost-api.v1 and p6-earned-value-read-model.v1
 * HTTP routes backed by the SQLite preview store. Nothing is mocked or
 * injected into the page.
 *
 * Scenarios cover the empty baseline register, capturing the calculated
 * schedule from the UI, idempotent replay, a stale-revision conflict, measuring
 * earned value from the captured baseline, viewer read-only authorization, the
 * 1280x720 Persian right-to-left layout, and the Earned Value tab answering a
 * measurement the Cost window leaves unnamed.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/cost-capture-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it in the teardown, because the CI witness job builds and
 *   serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a preview you already serve;
 *   then nothing is booted and nothing is stopped.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-12";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "cost-capture-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `cost-capture-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const baselineId = `E2E-BL-${stamp}`;
const expenseId = `E2E-EXP-CAP-${stamp}`;
const EXPENSE_ACTIVITY = "A130";
const DATA_DATE = "2026-10-12";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];
const cells = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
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
  const file = `cost-capture-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setLanguage(page, locale) {
  const changed = await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    if (select.value === ${JSON.stringify(locale)}) return true;
    select.value = ${JSON.stringify(locale)};
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `language selector did not accept ${locale}`);
  await sleep(900);
}

async function openCost(page) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="cost"]')];
    const button = buttons.find((item) => item.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "Cost menu button is missing");
  await page.waitForSelector("[data-cost-page] .cp-register-toolbar", "cost overview window");
  await page.waitFor(
    `(() => {
      const page = document.querySelector("[data-cost-page]");
      if (!page) return false;
      const text = page.textContent || "";
      return !text.includes("Reading stored expenses") && !text.includes("Reading baselines");
    })()`,
    "cost overview settled",
  );
  await sleep(500);
}

const costState = `(() => {
  const page = document.querySelector("[data-cost-page]");
  const select = page?.querySelector('select[name="evm-baseline"]');
  const result = page?.querySelector("[data-cost-evm-result]");
  const notice = page?.querySelector("[data-cost-notice]");
  return {
    heading: page?.querySelector(":scope > .cp-register-toolbar strong")?.textContent?.trim() ?? null,
    baselines: select ? [...select.options].map((option) => option.value) : [],
    selectedBaseline: select?.value ?? null,
    baselineOptionsText: select ? [...select.options].map((option) => option.textContent.trim()) : [],
    noBaselineText: page?.textContent.includes("No baseline is stored.") ?? false,
    captureNew: Boolean(page?.querySelector('[data-cost-capture-action="new"]')),
    captureForm: Boolean(page?.querySelector("[data-cost-capture-form]")),
    captureFields: page?.querySelector("[data-cost-capture-form]")
      ? {
          id: page.querySelector('[data-cost-capture-form] input[name="capture-baseline-id"]')?.value ?? null,
          name: page.querySelector('[data-cost-capture-form] input[name="capture-name"]')?.value ?? null,
          type: page.querySelector('[data-cost-capture-form] select[name="capture-type"]')?.value ?? null,
          currency: page.querySelector('[data-cost-capture-form] input[name="capture-currency"]')?.value ?? null,
        }
      : null,
    measureEnabled: !(page?.querySelector('[data-cost-evm-form] button[type="submit"]')?.disabled ?? true),
    evmForm: page?.querySelector("[data-cost-evm-form]")
      ? {
          dataDate: page.querySelector('[data-cost-evm-form] input[name="evm-data-date"]')?.value ?? null,
          currency: page.querySelector('[data-cost-evm-form] input[name="evm-currency"]')?.value ?? null,
          method: page.querySelector('[data-cost-evm-form] select[name="evm-etc-method"]')?.value ?? null,
          // The list and its wording, not just the selection: the panel has to say where an
          // unnamed measurement comes from, and no stored spelling may paint an option (PRO-003c).
          methodOptions: [...page.querySelectorAll('[data-cost-evm-form] select[name="evm-etc-method"] option')].map(
            (option) => ({
              value: option.value,
              label: option.textContent.trim(),
              selected: option.selected,
            }),
          ),
          formText: page.querySelector('[data-cost-evm-form]')?.textContent ?? "",
        }
      : null,
    notice: notice ? { kind: notice.dataset.state, text: notice.textContent.trim() } : null,
    result: result
      ? Object.fromEntries([...result.querySelectorAll("label")].map((label) => [
          label.firstChild?.textContent?.trim() ?? "",
          label.querySelector("input")?.value ?? null,
        ]))
      : null,
    page: Boolean(page),
  };
})()`;

/** The earned-value result renders below the capture panel, so a viewport shot of it needs a scroll. */
async function showResult(page) {
  await page.evaluate(`(() => {
    const result = document.querySelector("[data-cost-evm-result]");
    if (result) result.scrollIntoView({ block: "center" });
    return Boolean(result);
  })()`);
  await sleep(250);
}

async function readCost(page) {
  return page.evaluate(costState);
}

async function api(page, method, path, body, extraHeaders = {}) {
  return page.evaluate(
    `(async () => {
      const session = await (await fetch("/api/session")).json();
      const projects = await (await fetch("/api/projects")).json();
      const project = (projects.projects || []).find((item) => item.project_id === ${JSON.stringify(PROJECT)});
      const headers = {
        "Content-Type": "application/json",
        "X-Tenant-Id": session.tenant_id,
        "X-Project-Id": ${JSON.stringify(PROJECT)},
        "X-Project-Revision": String(project ? project.revision : ""),
        ...${JSON.stringify(extraHeaders)},
      };
      const response = await fetch(${JSON.stringify(path)}, {
        method: ${JSON.stringify(method)},
        headers,
        ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
      });
      return { status: response.status, body: await response.json().catch(() => null) };
    })()`,
    { awaitPromise: true },
  );
}

function baselineUrl(suffix = "") {
  return `/api/projects/${PROJECT}/p6/baselines${suffix}`;
}

async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    const logoutStatus = await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
      { awaitPromise: true },
    );
    assert([0, 200, 302, 303].includes(logoutStatus), `unexpected logout status ${logoutStatus}`);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
  await page.click('[data-project-id="preview-rps-01"]');
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1400);
  await setLanguage(page, "en");
}

/**
 * The Earned Value tab as a PUT body (ch. 14 printed p. 57 of 187, p6_earned_value_defaults.py:299-314).
 *
 * A section payload is merged over the stored row field by field, so a key that is absent keeps its
 * stored value and a key the tab does not have is refused outright. That is why the three technique
 * fields are only named when the row actually holds one, while the factor is always named: p. 57
 * leaves the PF cell blank for every method but USER_PF, and a blank is the cleared field the route
 * reads as ``None`` (_factor_value, p6_earned_value_defaults.py:224-237).
 */
function tabPayload(tab, etcTechnique) {
  const payload = { performance_factor: etcTechnique === "USER_PF" ? (tab.performance_factor ?? null) : null };
  if (etcTechnique) payload.etc_technique = etcTechnique;
  if (typeof tab.performance_technique === "string" && tab.performance_technique) {
    payload.performance_technique = tab.performance_technique;
  }
  if (typeof tab.calculation_mode === "string" && tab.calculation_mode) {
    payload.calculation_mode = tab.calculation_mode;
  }
  return payload;
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });

  const report = {
    contract: "cubi-cost-capture-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    project: PROJECT,
    baselineId,
    expenseId,
    dataDate: DATA_DATE,
    cells,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
    await loginAs(page, "Planner");
    await openCost(page);

    await scenario("01", "Cost Overview without baselines shows the capture entry point and no fabricated values", async () => {
      const state = await readCost(page);
      assert(state.page, "cost overview page missing");
      assert(state.noBaselineText, "the empty baseline register is not stated");
      assert(state.baselines.length === 0, `baselines unexpectedly present: ${JSON.stringify(state.baselines)}`);
      assert(state.captureNew && !state.captureForm, "capture does not start in browse mode");
      assert(!state.measureEnabled, "earned value can be measured without a baseline");
      assert(state.result === null, "an earned-value result is shown without a measurement");
      await capture(page, "01-cost-empty");
      return { baselines: state.baselines.length, captureNew: state.captureNew };
    });

    let expense = null;
    await scenario("02", "a stored expense rolls into the captured baseline budget", async () => {
      const created = await api(page, "POST", `/api/projects/${PROJECT}/p6/expenses`, {
        expense_id: expenseId,
        name: "E2E captured baseline expense",
        category: "equipment",
        currency: "USD",
        activity_id: EXPENSE_ACTIVITY,
        planned_cost: "1000.00",
      });
      assert(created.status === 200, `expense create status ${created.status}: ${JSON.stringify(created.body)}`);
      expense = created.body;
      const row = expense.expense ?? expense.p6_expense ?? expense;
      assert(row.expense_id === expenseId, `stored expense ${JSON.stringify(expense)}`);
      const readBack = await api(page, "GET", `/api/projects/${PROJECT}/p6/expenses/${encodeURIComponent(expenseId)}`);
      assert(readBack.status === 200, `expense read-back status ${readBack.status}`);
      const stored = readBack.body?.expense ?? readBack.body?.p6_expense ?? readBack.body;
      assert(stored.planned_cost === "1000.00" && stored.currency === "USD", `stored expense ${JSON.stringify(stored)}`);
      return { expenseId, activity: stored.activity_id, planned: stored.planned_cost };
    });

    await scenario("03", "capturing from the UI stores the calculated schedule as an immutable baseline", async () => {
      await page.click('[data-cost-capture-action="new"]');
      await page.waitForSelector("[data-cost-capture-form]", "capture form");
      await page.setInput('[data-cost-capture-form] input[name="capture-baseline-id"]', baselineId);
      await page.setInput('[data-cost-capture-form] input[name="capture-name"]', "E2E captured schedule");
      await page.setSelect('[data-cost-capture-form] select[name="capture-type"]', "USER_SELECTED");
      await page.setInput('[data-cost-capture-form] input[name="capture-currency"]', "USD");
      await page.setInput('[data-cost-capture-form] input[name="capture-notes"]', "Captured by the Cost Overview browser acceptance.");
      await capture(page, "03-capture-form");
      await page.click('[data-cost-capture-form] button[type="submit"]');
      await page.waitFor(
        `document.querySelector('[data-cost-notice][data-state="ok"]')?.textContent?.includes("Baseline captured from the calculated schedule.") ?? false`,
        "capture success notice",
      );
      await page.waitFor(
        `Boolean(document.querySelector('[data-cost-page] select[name="evm-baseline"] option[value="${baselineId}"]'))`,
        "captured baseline listed",
      );
      await sleep(500);
      const state = await readCost(page);
      assert(!state.captureForm, "the capture form did not close after success");
      assert(state.baselines.includes(baselineId), `captured baseline not listed: ${JSON.stringify(state.baselines)}`);
      assert(state.selectedBaseline === baselineId, `captured baseline not selected (${state.selectedBaseline})`);
      const stored = await api(page, "GET", baselineUrl());
      const rows = (stored.body?.baselines ?? []).map((row) => row.baseline ?? row);
      assert(rows.filter((row) => row.baseline_id === baselineId).length === 1, `stored baselines ${JSON.stringify(rows)}`);
      const metadata = rows.find((row) => row.baseline_id === baselineId);
      assert(metadata.baseline_type === "USER_SELECTED" && metadata.source_revision === 7, `baseline metadata ${JSON.stringify(metadata)}`);
      await capture(page, "03-captured-baseline-selected");
      return { metadata, listed: state.baselines };
    });

    await scenario("04", "replaying the same capture is idempotent and never duplicates rows", async () => {
      const replay = await api(page, "POST", baselineUrl("/capture"), {
        contract_version: "p6-baseline-capture-api.v1",
        expected_revision: 7,
        baseline_id: baselineId,
        name: "E2E captured schedule",
        baseline_type: "USER_SELECTED",
        notes: "Captured by the Cost Overview browser acceptance.",
        currency: "USD",
      });
      assert(replay.status === 200, `replay status ${replay.status}: ${JSON.stringify(replay.body)}`);
      assert(replay.body?.replayed === true, `replay flag ${JSON.stringify(replay.body?.replayed)}`);
      assert(replay.body?.baseline?.baseline_id === baselineId, `replay baseline ${JSON.stringify(replay.body?.baseline)}`);
      assert(replay.body?.counts?.activities > 0, `replay activity count ${JSON.stringify(replay.body?.counts)}`);
      assert(replay.body?.snapshot?.snapshot_id, "replay lost the snapshot identity");
      return {
        replayed: replay.body.replayed,
        counts: replay.body.counts,
        snapshot: replay.body.snapshot.snapshot_id,
        excluded: replay.body.excluded_activity_ids,
      };
    });

    await scenario("05", "a stale revision is rejected with a conflict and the page stays unchanged", async () => {
      const stale = await api(page, "POST", baselineUrl("/capture"), {
        contract_version: "p6-baseline-capture-api.v1",
        expected_revision: 6,
        baseline_id: `E2E-BL-STALE-${stamp}`,
        name: "Stale capture",
        baseline_type: "USER_SELECTED",
        currency: "USD",
      });
      assert(stale.status === 409, `stale status ${stale.status}: ${JSON.stringify(stale.body)}`);
      assert(stale.body?.code === "BASELINE_CAPTURE_STALE_REVISION", `stale code ${stale.body?.code}`);
      const state = await readCost(page);
      assert(state.selectedBaseline === baselineId, "a rejected write changed the selected baseline");
      return { status: stale.status, code: stale.body.code };
    });

    await scenario("06", "the captured baseline is measurable through the shared earned-value read model", async () => {
      await page.setSelect('[data-cost-evm-form] select[name="evm-baseline"]', baselineId);
      await page.setInput('[data-cost-evm-form] input[name="evm-data-date"]', DATA_DATE);
      await page.setInput('[data-cost-evm-form] input[name="evm-currency"]', "USD");
      await page.setSelect('[data-cost-evm-form] select[name="evm-etc-method"]', "PF_ONE");
      await capture(page, "06-evm-form");
      await page.click('[data-cost-evm-form] button[type="submit"]');
      await page.waitForSelector("[data-cost-evm-result]", "earned-value result");
      await sleep(400);
      const state = await readCost(page);
      const result = state.result ?? {};
      assert(state.notice === null || state.notice.kind !== "error", `measurement notice ${JSON.stringify(state.notice)}`);
      assert(result["Baseline"] === baselineId, `result baseline ${JSON.stringify(result["Baseline"])}`);
      assert(result["Data Date"] === DATA_DATE, `result data date ${JSON.stringify(result["Data Date"])}`);
      assert(result["Currency"] === "USD", `result currency ${JSON.stringify(result["Currency"])}`);
      assert(result["Budget at Completion"] === "1000.00", `result BAC ${JSON.stringify(result["Budget at Completion"])}`);
      assert(result["Planned Value"] && result["Planned Value"] !== "Not available", `planned value ${JSON.stringify(result["Planned Value"])}`);
      assert(result["Earned Value"] && result["Earned Value"] !== "Not available", `earned value ${JSON.stringify(result["Earned Value"])}`);
      const direct = await api(page, "POST", `/api/projects/${PROJECT}/p6/earned-value`, {
        contract_version: "p6-earned-value-read-model.v1",
        baseline_id: baselineId,
        data_date: DATA_DATE,
        currency: "USD",
        etc_method: "PF_ONE",
      });
      assert(direct.status === 200, `earned-value status ${direct.status}`);
      assert(direct.body?.earned_value?.budget_at_completion === "1000.00", `read model BAC ${JSON.stringify(direct.body?.earned_value?.budget_at_completion)}`);
      assert(result["Budget at Completion"] === direct.body.earned_value.budget_at_completion, "the page disagrees with the read model");
      await capture(page, "06-evm-result");
      const viewportWidth = await page.evaluate("window.innerWidth");
      cells.push({
        viewport: { width: 1366, height: 768 },
        locale: "en",
        baseline: baselineId,
        budgetAtCompletion: result["Budget at Completion"],
        plannedValue: result["Planned Value"],
        documentScrollWidth: await page.evaluate("document.documentElement.scrollWidth"),
        viewportWidth,
      });
      return {
        budgetAtCompletion: result["Budget at Completion"],
        plannedValue: result["Planned Value"],
        earnedValue: result["Earned Value"],
      };
    });

    await scenario("07", "the captured baseline survives a full page reload", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
      await sleep(700);
      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "workspace reload");
      await sleep(1500);
      await openCost(page);
      await page.waitFor(
        `Boolean(document.querySelector('[data-cost-page] select[name="evm-baseline"] option[value="${baselineId}"]'))`,
        "captured baseline after reload",
      );
      const state = await readCost(page);
      assert(state.baselines.includes(baselineId), `baseline missing after reload: ${JSON.stringify(state.baselines)}`);
      assert(state.captureNew && !state.captureForm, "capture entry point missing after reload");
      await capture(page, "07-after-reload-1920");
      cells.push({
        viewport: { width: 1920, height: 1080 },
        locale: "en",
        role: "planner",
        baselines: state.baselines.length,
        direction: await page.evaluate('document.documentElement.getAttribute("dir")'),
        documentScrollWidth: await page.evaluate("document.documentElement.scrollWidth"),
        viewportWidth: await page.evaluate("window.innerWidth"),
      });
      return { baselines: state.baselines };
    });

    await scenario("08", "a viewer sees the stored baseline read-only and cannot capture", async () => {
      await loginAs(page, "Viewer");
      await openCost(page);
      const state = await readCost(page);
      assert(state.baselines.includes(baselineId), "the stored baseline is not readable by a viewer");
      assert(!state.captureNew && !state.captureForm, "a viewer is offered the capture form");
      const denied = await api(page, "POST", baselineUrl("/capture"), {
        contract_version: "p6-baseline-capture-api.v1",
        expected_revision: 7,
        baseline_id: `E2E-BL-VIEWER-${stamp}`,
        name: "Viewer capture",
        baseline_type: "USER_SELECTED",
        currency: "USD",
      });
      assert(denied.status === 403, `viewer capture status ${denied.status}: ${JSON.stringify(denied.body)}`);
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await sleep(700);
      await setLanguage(page, "fa");
      const settled = await readCost(page);
      assert(settled.heading, "cost heading missing in Persian layout");
      assert(!settled.captureNew, "capture button visible in Persian viewer layout");
      await capture(page, "08-fa-rtl-1280x720-viewer");
      const direction = await page.evaluate('document.documentElement.getAttribute("dir")');
      assert(direction === "rtl", `document direction ${direction}`);
      cells.push({
        viewport: { width: 1280, height: 720 },
        locale: "fa",
        role: "viewer",
        direction,
        documentScrollWidth: await page.evaluate("document.documentElement.scrollWidth"),
        viewportWidth: await page.evaluate("window.innerWidth"),
      });
      return { status: denied.status, baselines: settled.baselines.length, direction };
    });

    await scenario("09", "the capture form stays inside a 1280x720 Persian right-to-left workspace", async () => {
      await loginAs(page, "Planner");
      await openCost(page);
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await sleep(700);
      await setLanguage(page, "fa");
      await page.click('[data-cost-capture-action="new"]');
      await page.waitForSelector("[data-cost-capture-form]", "Persian capture form");
      await sleep(400);
      const direction = await page.evaluate('document.documentElement.getAttribute("dir")');
      assert(direction === "rtl", `document direction ${direction}`);
      const metrics = await page.evaluate(`(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        viewportWidth: window.innerWidth,
        formVisible: Boolean(document.querySelector("[data-cost-capture-form]")),
        currency: document.querySelector('[data-cost-capture-form] input[name="capture-currency"]')?.value ?? null,
        type: document.querySelector('[data-cost-capture-form] select[name="capture-type"]')?.value ?? null,
      }))()`);
      assert(metrics.formVisible, "the capture form is not visible in the Persian layout");
      assert(metrics.scrollWidth <= metrics.viewportWidth + 1, `Persian layout overflows (${metrics.scrollWidth} > ${metrics.viewportWidth})`);
      assert(metrics.type === "PRIMARY", `default baseline type ${metrics.type}`);
      await capture(page, "09-fa-rtl-1280x720-capture-form");
      await page.click('[data-cost-capture-action="cancel"]');
      await page.waitFor(
        `!document.querySelector("[data-cost-capture-form]")`,
        "capture form cancelled",
      );
      cells.push({
        viewport: { width: 1280, height: 720 },
        locale: "fa",
        role: "planner",
        direction,
        currencyDefault: metrics.currency,
        documentScrollWidth: metrics.scrollWidth,
        viewportWidth: metrics.viewportWidth,
      });
      return { direction, currencyDefault: metrics.currency };
    });

    // PRO-003c. Ch. 14 printed p. 57 of 187 opens the tab with "The Earned Value tab enables you to
    // specify default settings for calculating earned value", and the glossary at ch. 15 printed p. 6
    // of 28 makes that default the answer for a measurement that names no technique. ADM-004f stored
    // the tab and applied it in the read model (p6_earned_value_read_model.py:560-569, served by
    // preview/runtime.py:2248), but the Cost window named "REMAINING_COST" on every submit, so the
    // administrator's cell could never be reached from the one window that measures. What follows is
    // that half: the panel opens on the tab, an unnamed submit posts without the key, the answer says
    // who set the method, a named submit still wins, and the tab goes back as it was found.
    await scenario("10", "an unnamed measurement is answered by the Earned Value tab, not by the window", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
      await loginAs(page, "Project administrator");
      await openCost(page);
      await page.setSelect('[data-cost-evm-form] select[name="evm-baseline"]', baselineId);
      await page.setInput('[data-cost-evm-form] input[name="evm-data-date"]', DATA_DATE);
      await page.setInput('[data-cost-evm-form] input[name="evm-currency"]', "USD");

      const prefsPath = `/api/projects/${PROJECT}/administration/preferences`;
      const readTab = async () =>
        page.evaluate(`(async () => {
          const response = await fetch(${JSON.stringify(prefsPath)});
          return { status: response.status, body: await response.json().catch(() => null) };
        })()`, { awaitPromise: true });
      const panel = await readCost(page);
      const options = panel.evmForm?.methodOptions ?? [];
      assert(options.length > 0, "the earned-value panel offers no ETC method choices");
      assert(options[0].value === "" && /Earned Value tab default/.test(options[0].label),
        `the panel does not open on the tab: ${JSON.stringify(options[0])}`);
      assert(options[0].selected && panel.evmForm.method === "",
        `the panel opened on ${JSON.stringify(panel.evmForm.method)} instead of on the tab`);
      assert(options.map((option) => option.value).join(",") === ",REMAINING_COST,PF_ONE,PF_CPI,PF_CPI_SPI,USER_PF",
        `method list ${JSON.stringify(options.map((option) => option.value))}`);
      const painted = options.map((option) => option.label).join(" | ");
      for (const stored of ["REMAINING_COST", "PF_ONE", "PF_CPI", "PF_CPI_SPI", "USER_PF"]) {
        assert(!painted.includes(stored), `${stored} is painted with its stored spelling: ${painted}`);
      }
      await capture(page, "10-panel-opens-on-the-earned-value-tab");

      const found = await readTab();
      assert(found.status === 200, `preferences read status ${found.status}: ${JSON.stringify(found.body)}`);
      const row = found.body ?? {};
      const storedTab = row.earned_value ?? {};
      const putTab = (tab) =>
        page.evaluate(`(async () => {
          const read = await fetch(${JSON.stringify(prefsPath)}).then((response) => response.json());
          const response = await fetch(${JSON.stringify(prefsPath)}, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              currency: read.currency,
              unit_of_measure: read.unit_of_measure,
              date_display: read.date_display,
              decimal_places: read.decimal_places,
              fiscal_year_start_month: read.fiscal_year_start_month,
              wbs_category_name: read.wbs_category_name,
              earned_value: ${JSON.stringify(tab)},
              expected_revision: read.revision,
            }),
          });
          return { status: response.status, body: await response.json().catch(() => null) };
        })()`, { awaitPromise: true });
      const stored = await putTab(tabPayload(storedTab, "PF_ONE"));
      assert(stored.status === 200, `tab write status ${stored.status}: ${JSON.stringify(stored.body)}`);
      assert(stored.body?.earned_value?.etc_technique === "PF_ONE", `stored tab ${JSON.stringify(stored.body?.earned_value)}`);

      await page.click('[data-cost-evm-form] button[type="submit"]');
      await page.waitFor(
        `(() => {
          const labels = [...document.querySelectorAll('[data-cost-evm-result] label')];
          const setBy = labels.find((label) => (label.firstChild?.textContent ?? "").trim() === "Method set by");
          return setBy?.querySelector("input")?.value === "Earned Value tab (Admin Preferences)";
        })()`,
        "the tab answered the unnamed measurement",
      );
      const byTab = await readCost(page);
      const tabResult = byTab.result ?? {};
      const pfOne = options.find((option) => option.value === "PF_ONE");
      assert(byTab.notice === null || byTab.notice.kind !== "error", `tab measurement notice ${JSON.stringify(byTab.notice)}`);
      assert(tabResult["ETC Method"] === pfOne.label,
        `the answer is not the panel's own wording for PF_ONE: ${JSON.stringify(tabResult["ETC Method"])}`);
      assert(tabResult["Method set by"] === "Earned Value tab (Admin Preferences)",
        `method set by ${JSON.stringify(tabResult["Method set by"])}`);
      const unnamed = await api(page, "POST", `/api/projects/${PROJECT}/p6/earned-value`, {
        contract_version: "p6-earned-value-read-model.v1",
        baseline_id: baselineId,
        data_date: DATA_DATE,
        currency: "USD",
      });
      assert(unnamed.status === 200, `key-less read model status ${unnamed.status}: ${JSON.stringify(unnamed.body)}`);
      const unnamedEvm = unnamed.body?.earned_value ?? {};
      assert(unnamedEvm.etc_method === "PF_ONE", `read model answered ${JSON.stringify(unnamedEvm.etc_method)}`);
      assert(Math.abs(Number(tabResult["Estimate to Complete"]) - Number(unnamedEvm.estimate_to_complete)) < 0.005,
        `the page prices ETC ${tabResult["Estimate to Complete"]} where the key-less read model says ${unnamedEvm.estimate_to_complete}`);
      await showResult(page);
      await capture(page, "10-earned-value-tab-answered-the-window");

      // USER_PF, not REMAINING_COST, is the named counterweight: this preview baseline carries no
      // remaining cost, and the core refuses to invent one (earned_value.py:209-212,
      // EARNED_VALUE_REMAINING_COST_REQUIRED - run 51028997798 measured that refusal as the page's own
      // 400). A factor the administrator did not store prices the same remaining budget twice over,
      // so the two measurements must disagree in both the method they name and the number they give.
      await page.setSelect('[data-cost-evm-form] select[name="evm-etc-method"]', "USER_PF");
      // The change re-renders the panel, and the factor input only exists enabled after that render:
      // typing into the node the select replaced would type into a detached element.
      await sleep(400);
      await page.setInput('[data-cost-evm-form] input[name="evm-performance-factor"]', "2");
      await page.click('[data-cost-evm-form] button[type="submit"]');
      await page.waitFor(
        `(() => {
          const labels = [...document.querySelectorAll('[data-cost-evm-result] label')];
          const setBy = labels.find((label) => (label.firstChild?.textContent ?? "").trim() === "Method set by");
          return setBy?.querySelector("input")?.value === "This measurement";
        })()`,
        "the named measurement replaced the tab's answer",
      );
      const named = await readCost(page);
      const namedResult = named.result ?? {};
      const userPf = options.find((option) => option.value === "USER_PF");
      assert(named.notice === null || named.notice.kind !== "error", `named measurement notice ${JSON.stringify(named.notice)}`);
      assert(namedResult["ETC Method"] === userPf.label,
        `a named method is not painted the panel's way: ${JSON.stringify(namedResult["ETC Method"])}`);
      assert(namedResult["Method set by"] === "This measurement",
        `a named measurement still credits the tab: ${JSON.stringify(namedResult["Method set by"])}`);
      assert(Number(namedResult["Performance Factor"]) === 2 && Number(tabResult["Performance Factor"]) === 1,
        `the tab's factor travelled to a named measurement: ${JSON.stringify(tabResult["Performance Factor"])} then ${JSON.stringify(namedResult["Performance Factor"])}`);
      const explicit = await api(page, "POST", `/api/projects/${PROJECT}/p6/earned-value`, {
        contract_version: "p6-earned-value-read-model.v1",
        baseline_id: baselineId,
        data_date: DATA_DATE,
        currency: "USD",
        etc_method: "USER_PF",
        performance_factor: "2",
      });
      assert(explicit.status === 200, `named read model status ${explicit.status}: ${JSON.stringify(explicit.body)}`);
      assert(Math.abs(Number(namedResult["Estimate to Complete"]) - Number(explicit.body?.earned_value?.estimate_to_complete)) < 0.005,
        "the named measurement disagrees with the read model it posted");
      assert(Math.abs(Number(namedResult["Estimate to Complete"]) - 2 * Number(tabResult["Estimate to Complete"])) < 0.005,
        `the named factor did not price the tab's own remaining budget: ${tabResult["Estimate to Complete"]} then ${namedResult["Estimate to Complete"]}`);
      // The blank string the window used to be able to send is refused by the route's own guard
      // (project_lifecycle_routes.py:12071-12074), which is why an unnamed choice omits the key.
      const blank = await api(page, "POST", `/api/projects/${PROJECT}/p6/earned-value`, {
        contract_version: "p6-earned-value-read-model.v1",
        baseline_id: baselineId,
        data_date: DATA_DATE,
        currency: "USD",
        etc_method: "",
      });
      assert(blank.status === 400 && blank.body?.code === "EVM_ETC_METHOD_INVALID",
        `blank method status ${blank.status}: ${JSON.stringify(blank.body)}`);

      const restored = await putTab(tabPayload(storedTab, storedTab.etc_technique));
      assert(restored.status === 200, `tab restore status ${restored.status}: ${JSON.stringify(restored.body)}`);
      const after = await readTab();
      const backTo = after.body?.earned_value ?? {};
      assert(backTo.etc_technique === storedTab.etc_technique,
        `the tab did not go back as it was found: ${JSON.stringify(backTo)} after ${JSON.stringify(storedTab)}`);
      assert(backTo.performance_factor === (storedTab.performance_factor ?? null),
        `the restore lost the stored factor: ${JSON.stringify(backTo.performance_factor)}`);
      // The two ways of asking for the restored tab must be indistinguishable. Naming the method
      // outright is the control: run 51031525848 found the preview's own stored technique is
      // REMAINING_COST, which the core refuses to price on this baseline, so the key-less answer is a
      // 400 rather than a number - and a 400 that only the tab's method could have produced.
      const evmPath = `/api/projects/${PROJECT}/p6/earned-value`;
      const afterRestore = await api(page, "POST", evmPath, {
        contract_version: "p6-earned-value-read-model.v1",
        baseline_id: baselineId,
        data_date: DATA_DATE,
        currency: "USD",
      });
      const namedRestored = await api(page, "POST", evmPath, {
        contract_version: "p6-earned-value-read-model.v1",
        baseline_id: baselineId,
        data_date: DATA_DATE,
        currency: "USD",
        etc_method: storedTab.etc_technique,
      });
      assert(afterRestore.status === namedRestored.status,
        `an unnamed measurement answered the restored tab differently: ${afterRestore.status} against ${JSON.stringify(namedRestored.body)}`);
      assert((afterRestore.body?.code ?? null) === (namedRestored.body?.code ?? null),
        `status ${afterRestore.status} codes ${JSON.stringify(afterRestore.body?.code)} against ${JSON.stringify(namedRestored.body?.code)}`);
      if (afterRestore.status === 200) {
        assert((afterRestore.body?.earned_value ?? {}).etc_method === backTo.etc_technique,
          `an unnamed measurement outlived the tab it was answered by: ${JSON.stringify(afterRestore.body?.earned_value?.etc_method)}`);
      } else {
        assert(afterRestore.body?.code === "EARNED_VALUE_REMAINING_COST_REQUIRED",
          `the restored tab refused with ${JSON.stringify(afterRestore.body?.code)}: ${JSON.stringify(afterRestore.body)}`);
        assert(backTo.etc_technique === "REMAINING_COST",
          `the restored tab is ${JSON.stringify(backTo.etc_technique)}, which the core prices`);
      }
      const restoredAnswer = afterRestore.status === 200
        ? (afterRestore.body?.earned_value ?? {}).etc_method
        : `${afterRestore.body?.code}`;

      await setLanguage(page, "fa");
      const persian = await readCost(page);
      const faOptions = persian.evmForm?.methodOptions ?? [];
      assert(/پیش‌فرض زبانهٔ ارزش کسب‌شده/.test(faOptions[0]?.label ?? ""),
        `the Persian panel does not name the tab: ${JSON.stringify(faOptions[0]?.label)}`);
      await capture(page, "10-fa-panel-opens-on-the-tab");

      cells.push({
        viewport: { width: 1366, height: 768 },
        locale: "fa",
        role: "project_admin",
        tabMethod: "PF_ONE",
        etcFromTab: tabResult["Estimate to Complete"],
        factorFromTab: String(tabResult["Performance Factor"] ?? ""),
        namedMethod: "USER_PF",
        etcNamed: namedResult["Estimate to Complete"],
        factorNamed: String(namedResult["Performance Factor"] ?? ""),
        blankRefused: `${blank.status}/${blank.body?.code}`,
        tabRestoredTo: backTo.etc_technique,
        restoredAnswer,
      });
      return {
        openedOn: options[0].label,
        tabAnswer: tabResult["ETC Method"],
        etcFromTab: tabResult["Estimate to Complete"],
        etcNamed: namedResult["Estimate to Complete"],
        blank: blank.body?.code,
        restored: backTo.etc_technique,
        restoredAnswer,
      };
    });

    assert(exceptions.length === 0, `runtime exceptions: ${exceptions.join(" | ")}`);
    assert(consoleErrors.length === 0, `console errors: ${consoleErrors.join(" | ")}`);
    assert(apiFailures.length === 0, `HTTP 5xx responses: ${JSON.stringify(apiFailures)}`);
    report.finishedAt = new Date().toISOString();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "cost-capture-v26.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "cost-capture-v26.json"), JSON.stringify(report, null, 2));
    log(`\nPASS ${scenarios.length} scenarios, ${screenshots.length} screenshots at ${testedCodeSha}`);
  } catch (error) {
    report.finishedAt = new Date().toISOString();
    report.error = String(error && error.stack ? error.stack : error);
    // An abort is a scenario of its own. Without it the stamp below sees only the checks that did
    // run and reports a green artifact for a run that never finished.
    scenarios.push({ id: "cost-capture-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: report.error });
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "cost-capture-v26.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "cost-capture-v26.json"), JSON.stringify(report, null, 2));
    throw error;
  } finally {
    // The preview is this harness's own process and temp database, and CI will not clean them up.
    // Released before the stamp and the write, so a hung server cannot hold the job open.
    if (witness) await witness.stop();
    page.cdp.close();
    chrome.cdp.close();
    await chrome.stop();
  }
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
