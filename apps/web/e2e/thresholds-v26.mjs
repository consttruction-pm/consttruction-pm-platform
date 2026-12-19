#!/usr/bin/env node
/**
 * Browser E2E for the Version 26 project threshold register, including the
 * matrix row 120 Status-column gesture.
 *
 * It drives the real local full-stack preview on project preview-rps-01 with
 * headless Chrome through the DevTools protocol. Every threshold definition and
 * monitoring run is read from and written to the real p6-threshold-api.v1 HTTP
 * routes and SQLite preview repository; no page fixture is injected and no API
 * response is mocked. Monitoring reads actual expense rows through the same
 * authoritative cost store the rest of the platform uses.
 *
 * Scenarios cover the empty register, definition creation, normal, warning and
 * issue monitoring levels, one issue per breach transition, immutable runs and
 * history, revision-guarded edit plus a stale 409, register filters, and then
 * row 120 exactly as Help states it (Adding and Assigning Thresholds > Disable
 * or enable a threshold, corpus 16907-16910: "Select the threshold, then
 * double-click in the Status column and select Disabled or Enabled"): a REAL
 * double-click (CDP mouse events, so the browser synthesizes the dblclick)
 * opens the in-place editor with exactly Disabled/Enabled in Help's words, the
 * choice stores the wire code through the same PATCH the window sends, the
 * historical issue and runs stay listed while disabled (corpus 16889-16890),
 * a full window reload keeps the stored state, re-enabling resumes monitoring,
 * and deletion removes the generated issue with the threshold (corpus
 * 16900-16903). Viewer read-only authorization and the 1280x720 Persian
 * right-to-left layout close the run.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/thresholds-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it as the first thing the finally does, because the CI
 *   witness job builds and serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a
 *   preview you already serve; then nothing is booted and nothing is stopped.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-12";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "thresholds-v26");
const evidenceDir = process.env.CUBI_EVIDENCE_DIR || join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `thresholds-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const thresholdId = `E2E-TH-${stamp}`;
const expenseWarningId = `E2E-THEXP-${stamp}-WARN`;
const expenseIssueId = `E2E-THEXP-${stamp}-ISSUE`;

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];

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

const registerState = `(() => {
  const page = document.querySelector("[data-thresholds-page]");
  const cells = (row) => [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim());
  const thresholds = [...page?.querySelectorAll("[data-threshold-row]") ?? []].map((row) => {
    const values = cells(row);
    const id = row.dataset.thresholdId;
    const statusCell = row.querySelector("[data-threshold-status-cell]");
    const editor = row.querySelector("[data-threshold-status-editor]");
    return {
      id,
      name: row.querySelector("td span")?.textContent?.trim() ?? null,
      subject: values[1],
      parameter: values[2],
      bounds: values[3],
      levels: values[4],
      manager: values[5],
      status: values[6],
      wireStatus: statusCell?.dataset.thresholdStatus ?? null,
      wireRevision: statusCell?.dataset.thresholdRevision ?? null,
      editorOptions: editor
        ? [...editor.options].map((option) => ({ text: option.textContent.trim(), value: option.value, selected: option.selected }))
        : null,
      selected: row.classList.contains("is-selected"),
      edit: Boolean(page.querySelector('[data-threshold-edit="' + id + '"]')),
      remove: Boolean(page.querySelector('[data-threshold-delete="' + id + '"]')),
    };
  });
  const runs = [...page?.querySelectorAll(".cp-threshold-runs tbody tr") ?? []].map((row) => {
    const values = cells(row);
    return { sequence: Number(values[0]), observed: values[1], level: values[2], issue: values[3], occurred: values[4] };
  });
  const history = [...page?.querySelectorAll(".cp-threshold-history li") ?? []].map((item) => item.textContent.trim());
  const form = page?.querySelector("[data-threshold-form]");
  const notice = page?.querySelector("[data-threshold-notice]");
  return {
    activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    heading: page?.querySelector(":scope > .cp-register-toolbar strong")?.textContent?.trim() ?? null,
    reading: (page?.textContent ?? "").includes("Reading project thresholds"),
    empty: [...page?.querySelectorAll(".cp-calendar-empty") ?? []].map((item) => item.textContent.trim()),
    thresholds,
    runs,
    history,
    notice: notice ? { kind: notice.dataset.state, text: notice.textContent.trim() } : null,
    newThreshold: Boolean(page?.querySelector('[data-threshold-action="new"]')),
    monitor: page?.querySelector("[data-threshold-monitor]")
      ? { id: page.querySelector("[data-threshold-monitor]").dataset.thresholdId, disabled: page.querySelector("[data-threshold-monitor]").disabled }
      : null,
    form: form ? {
      id: form.querySelector('input[name="threshold-id"]')?.value ?? null,
      readonly: Boolean(form.querySelector('input[name="threshold-id"]')?.hasAttribute("readonly")),
      name: form.querySelector('input[name="threshold-name"]')?.value ?? null,
      subject: form.querySelector('select[name="threshold-subject"]')?.value ?? null,
      parameter: form.querySelector('select[name="threshold-parameter"]')?.value ?? null,
      currency: form.querySelector('input[name="threshold-currency"]')?.value ?? null,
      lower: form.querySelector('input[name="threshold-lower"]')?.value ?? null,
      upper: form.querySelector('input[name="threshold-upper"]')?.value ?? null,
      warning: form.querySelector('input[name="threshold-warning"]')?.value ?? null,
      issue: form.querySelector('input[name="threshold-issue"]')?.value ?? null,
    } : null,
    page: Boolean(page),
  };
})()`;

async function capture(page, name) {
  const file = `thresholds-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setLanguage(page, locale) {
  const changed = await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = ${JSON.stringify(locale)};
    if (select.value !== ${JSON.stringify(locale)}) return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `language selector did not accept ${locale}`);
  await sleep(900);
}

async function openMenu(page, key, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="${key}"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${key} menu button is missing`);
  await page.waitForSelector(selector, label, 20000);
  await sleep(600);
}

async function openThresholds(page) {
  await openMenu(page, "thresholds", "[data-thresholds-page] .cp-register-toolbar", "thresholds panel");
  await page.waitFor(
    `(() => {
      const page = document.querySelector("[data-thresholds-page]");
      return Boolean(page) && !page.textContent.includes("Reading project thresholds");
    })()`,
    "threshold register settled",
  );
  await sleep(400);
}

function thresholdUrl(suffix = "") {
  return `/api/projects/${PROJECT}/thresholds${suffix}`;
}

function costUrl(suffix) {
  return `/api/projects/${PROJECT}/cost${suffix}`;
}

async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json", "Idempotency-Key": "e2e-threshold-" + Math.random().toString(36).slice(2) },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json() };
  })()`, { awaitPromise: true });
}

async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    const logoutStatus = await page.evaluate(`(async () => {
      const response = await fetch("/preview/logout", { method: "POST", redirect: "manual" });
      return response.status;
    })()`, { awaitPromise: true });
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

async function createThreshold(page, values) {
  await page.click('[data-threshold-action="new"]');
  await page.waitForSelector("[data-threshold-form]", "threshold form");
  await page.setInput('[data-threshold-form] input[name="threshold-id"]', values.id);
  await page.setInput('[data-threshold-form] input[name="threshold-name"]', values.name);
  if (values.parameter) {
    await page.setSelect('[data-threshold-form] select[name="threshold-parameter"]', values.parameter);
    await page.waitForSelector("[data-threshold-form]", "threshold form after parameter change");
  }
  if (values.subject) {
    await page.setSelect('[data-threshold-form] select[name="threshold-subject"]', values.subject);
  }
  if (values.currency !== undefined) {
    await page.setInput('[data-threshold-form] input[name="threshold-currency"]', values.currency);
  }
  await page.setInput('[data-threshold-form] input[name="threshold-upper"]', values.upper);
  await page.setInput('[data-threshold-form] input[name="threshold-warning"]', values.warning);
  await page.setInput('[data-threshold-form] input[name="threshold-issue"]', values.issue);
  await page.setInput('[data-threshold-form] input[name="threshold-manager"]', values.manager);
  await page.click('[data-threshold-form] button[type="submit"]');
  await page.waitFor(
    `document.querySelector('[data-threshold-notice][data-state="ok"]')?.textContent?.includes("Threshold saved.") ?? false`,
    `threshold saved notice for ${values.id}`,
  );
  await page.waitForSelector(
    `[data-threshold-row][data-threshold-id="${values.id}"]`,
    `threshold row ${values.id}`,
  );
  await sleep(400);
}

async function selectThreshold(page, id) {
  await page.click(`[data-threshold-row][data-threshold-id="${id}"]`);
  await page.waitFor(
    `(() => {
      const page = document.querySelector("[data-thresholds-page]");
      if (!page) return false;
      const row = page.querySelector('[data-threshold-row][data-threshold-id="${id}"]');
      return Boolean(row?.classList.contains("is-selected")) &&
        !page.textContent.includes("Reading monitoring runs") &&
        !page.textContent.includes("Reading threshold history");
    })()`,
    `threshold ${id} details settled`,
  );
  await sleep(300);
}

/** Waits until every register loader has finished. The window paints "Reading
 *  project thresholds…", "Reading monitoring runs…" and "Reading threshold
 *  history…" while its reloads run, and an action's completion render merges
 *  with those loading renders in the same paint, so a window showing none of
 *  them has delivered everything the action promised. */
async function waitSettled(page, label) {
  await page.waitFor(
    `(() => {
      const page = document.querySelector("[data-thresholds-page]");
      if (!page) return false;
      const text = page.textContent || "";
      return !text.includes("Reading project thresholds") &&
        !text.includes("Reading monitoring runs") &&
        !text.includes("Reading threshold history");
    })()`,
    label,
    20000,
  );
}

/** Clicks Run monitoring and waits for the runs TABLE to carry the new row.
 *  Waiting on the notice is not proof of a new run: the notice is set before
 *  the runs reload starts, and the previous run's "Monitoring recorded" notice
 *  satisfies the match while the new response is still in flight — the harness
 *  fault this suite's row-120 run 3 died on (the served database held run 2
 *  while the DOM read raced the in-flight request). The row count is the state
 *  the scenarios assert, so that is what this waits for. */
async function runMonitor(page, id, expectedRuns) {
  await page.click(`[data-threshold-monitor][data-threshold-id="${id}"]`);
  await page.waitFor(
    `(() => {
      const page = document.querySelector("[data-thresholds-page]");
      if (!page) return false;
      const rows = page.querySelectorAll(".cp-threshold-runs tbody tr").length;
      const text = page.textContent || "";
      return rows >= ${expectedRuns} &&
        !text.includes("Reading project thresholds") &&
        !text.includes("Reading monitoring runs") &&
        !text.includes("Reading threshold history");
    })()`,
    `monitoring run recorded (runs table reached ${expectedRuns} rows)`,
    20000,
  );
  await sleep(300);
}

/** Help's gesture is a real double-click on the Status cell. CDP mouse events
 *  at the cell's centre make the browser synthesize the dblclick itself — the
 *  page's dblclick listener sees a genuine user event, not a synthetic one. */
async function realDoubleClickCell(page, selector) {
  const rect = await page.evaluate(`(() => {
    const cell = document.querySelector(${JSON.stringify(selector)});
    if (!cell) return null;
    const box = cell.getBoundingClientRect();
    return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
  })()`);
  assert(rect, `no cell for ${selector}`);
  for (const clickCount of [1, 2]) {
    await page.cdp.send("Input.dispatchMouseEvent", {
      type: "mousePressed", x: rect.x, y: rect.y, button: "left", clickCount,
    });
    await page.cdp.send("Input.dispatchMouseEvent", {
      type: "mouseReleased", x: rect.x, y: rect.y, button: "left", clickCount,
    });
    if (clickCount === 1) await sleep(60);
  }
}

/** Keyboard choice in the focused in-place editor (native select, native change). */
async function chooseStatusEditor(page, key) {
  const code = key === "ArrowUp" ? "ArrowUp" : "ArrowDown";
  const virtual = key === "ArrowUp" ? 38 : 40;
  await page.cdp.send("Input.dispatchKeyEvent", {
    type: "keyDown", key, code, windowsVirtualKeyCode: virtual,
  });
  await page.cdp.send("Input.dispatchKeyEvent", {
    type: "keyUp", key, code, windowsVirtualKeyCode: virtual,
  });
  await sleep(400);
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  const witness = await ensurePreview(baseUrl, log);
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
    if (url.includes("/api/") && params.response.status >= 500) {
      apiFailures.push({ status: params.response.status, url });
    }
  });

  const report = {
    contract: "cubi-thresholds-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    thresholdId,
    expenseWarningId,
    expenseIssueId,
    knownGaps: [
      {
        id: "d2-monitor-raises-on-disabled",
        detail: "Help 16889-16890 says 'no issues are generated' for a disabled threshold. The engine answers 400 THRESHOLD_INACTIVE instead of silently skipping the run (decision D2, owner's call still open); the window surfaces the code in the notice. The Help clause itself holds: no run is stored and no issue is generated while disabled.",
      },
    ],
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, "Planner");
    await openThresholds(page);

    await scenario("01", "فهرست آستانهٔ خالی و کنترل ساخت برای Planner نمایش داده می‌شود", async () => {
      const state = await page.evaluate(registerState);
      assert(state.page, "the thresholds page is missing");
      assert(state.activeMenu === "thresholds", `active menu is ${state.activeMenu}`);
      assert(state.heading === "Project Thresholds", `threshold heading is ${state.heading}`);
      assert(state.thresholds.length === 0, `register starts with ${state.thresholds.length} thresholds`);
      assert(state.empty.some((text) => /No thresholds are stored/.test(text)), `empty copy ${JSON.stringify(state.empty)}`);
      assert(state.newThreshold, "planner cannot open the threshold form");
      const stored = await api(page, "GET", thresholdUrl());
      assert(stored.status === 200 && stored.body.thresholds.length === 0, `server thresholds ${JSON.stringify(stored.body)}`);
      await capture(page, "01-empty-register");
      return { thresholds: 0 };
    });

    await scenario("02", "آستانهٔ هزینه با کران بالا، سطوح هشدار و مسئله و نسخهٔ ۱ ساخته می‌شود", async () => {
      await createThreshold(page, {
        id: thresholdId,
        name: "E2E expense ceiling",
        parameter: "expense_actual_total",
        subject: "cost",
        currency: "USD",
        upper: "100",
        warning: "10",
        issue: "50",
        manager: "preview-planner",
      });
      const state = await page.evaluate(registerState);
      const row = state.thresholds.find((item) => item.id === thresholdId);
      assert(row, `created threshold missing: ${JSON.stringify(state.thresholds)}`);
      // The Status column speaks Help's word (Enabled) while the cell carries the
      // wire code — D1 translates at the window, the wire stays active/inactive.
      assert(row.name === "E2E expense ceiling" && row.subject === "Cost", `row ${JSON.stringify(row)}`);
      assert(row.status === "Enabled", `status label is ${row.status}`);
      assert(row.wireStatus === "active" && row.wireRevision === "1", `status cell ${JSON.stringify(row)}`);
      assert(row.bounds === "— / 100" && row.levels === "10 / 50", `bounds/levels ${JSON.stringify(row)}`);
      const stored = await api(page, "GET", thresholdUrl(`/${encodeURIComponent(thresholdId)}`));
      assert(stored.status === 200 && stored.body.revision === 1, `stored threshold ${JSON.stringify(stored.body)}`);
      assert(stored.body.parameter === "expense_actual_total" && stored.body.currency === "USD", `stored parameter ${JSON.stringify(stored.body)}`);
      await capture(page, "02-created-threshold");
      return { row, stored: stored.body };
    });

    await scenario("03", "پایش اول مقدار واقعی صفر را عادی ثبت می‌کند و اجرای شمارهٔ ۱ را می‌سازد", async () => {
      await selectThreshold(page, thresholdId);
      const before = await page.evaluate(registerState);
      assert(before.monitor?.id === thresholdId, `monitor control ${JSON.stringify(before.monitor)}`);
      await runMonitor(page, thresholdId, 1);
      const state = await page.evaluate(registerState);
      assert(state.runs.length === 1, `runs ${JSON.stringify(state.runs)}`);
      assert(state.runs[0].sequence === 1 && state.runs[0].observed === "0 USD", `run ${JSON.stringify(state.runs[0])}`);
      assert(state.runs[0].level === "Normal" && state.runs[0].issue === "—", `run level/issue ${JSON.stringify(state.runs[0])}`);
      assert(state.notice?.kind === "ok", `notice ${JSON.stringify(state.notice)}`);
      const server = await api(page, "GET", thresholdUrl(`/${encodeURIComponent(thresholdId)}/runs`));
      assert(server.status === 200 && server.body.runs.length === 1, `server runs ${JSON.stringify(server.body)}`);
      await capture(page, "03-normal-run");
      return { runs: state.runs };
    });

    await scenario("04", "هزینهٔ ۱۲۰ دلاری با عبور از کران بالا سطح هشدار ایجاد می‌کند", async () => {
      const created = await api(page, "POST", costUrl("/expenses"), {
        expense_id: expenseWarningId,
        name: "E2E threshold expense warning",
        category: "material",
        currency: "USD",
        expense_date: "2026-11-01",
        accrual_type: "START",
        planned_amount: "120.00",
        actual_amount: "120.00",
        idempotency_key: `idem-${expenseWarningId}`,
      });
      assert(created.status === 200, `expense create ${JSON.stringify(created)}`);
      await runMonitor(page, thresholdId, 2);
      const state = await page.evaluate(registerState);
      assert(state.runs.length === 2, `runs ${JSON.stringify(state.runs)}`);
      assert(state.runs[0].sequence === 2 && state.runs[0].observed === "120 USD", `warning run ${JSON.stringify(state.runs[0])}`);
      assert(state.runs[0].level === "Warning" && state.runs[0].issue === "—", `warning level ${JSON.stringify(state.runs[0])}`);
      await capture(page, "04-warning-run");
      return { run: state.runs[0] };
    });

    await scenario("05", "هزینهٔ ۲۰۰ دلاری سطح مسئله را عبور می‌دهد و یک مسئلهٔ واقعی با شناسهٔ اجرا می‌سازد", async () => {
      const created = await api(page, "POST", costUrl("/expenses"), {
        expense_id: expenseIssueId,
        name: "E2E threshold expense issue",
        category: "material",
        currency: "USD",
        expense_date: "2026-11-03",
        accrual_type: "END",
        planned_amount: "200.00",
        actual_amount: "200.00",
        idempotency_key: `idem-${expenseIssueId}`,
      });
      assert(created.status === 200, `expense create ${JSON.stringify(created)}`);
      await runMonitor(page, thresholdId, 3);
      const state = await page.evaluate(registerState);
      assert(state.runs.length === 3, `runs ${JSON.stringify(state.runs)}`);
      const run = state.runs[0];
      assert(run.sequence === 3 && run.observed === "320 USD" && run.level === "Issue", `issue run ${JSON.stringify(run)}`);
      const issueId = `THR-${thresholdId}-R3`;
      assert(run.issue === issueId, `generated issue ${run.issue}`);
      const issue = await api(page, "GET", `/api/projects/${PROJECT}/p6/issues/${encodeURIComponent(issueId)}`);
      assert(issue.status === 200, `generated issue read ${JSON.stringify(issue)}`);
      assert(issue.body.issue.status === "open" && issue.body.issue.priority === "high", `generated issue ${JSON.stringify(issue.body.issue)}`);
      assert(state.notice?.text.includes(issueId), `breach notice ${JSON.stringify(state.notice)}`);
      await capture(page, "05-issue-run");
      return { run, issue: issue.body.issue };
    });

    await scenario("06", "پایش تکراری در همان سطح مسئله، مسئلهٔ تکراری نمی‌سازد", async () => {
      await runMonitor(page, thresholdId, 4);
      const state = await page.evaluate(registerState);
      assert(state.runs.length === 4, `runs ${JSON.stringify(state.runs)}`);
      assert(state.runs[0].sequence === 4 && state.runs[0].level === "Issue", `repeat run ${JSON.stringify(state.runs[0])}`);
      assert(state.runs[0].issue === "—", `repeat run generated ${state.runs[0].issue}`);
      await capture(page, "06-repeat-issue-run");
      return { run: state.runs[0] };
    });

    await scenario("07", "اجراهای تغییرناپذیر و تاریخچهٔ تعریف در پنل جزئیات خوانده می‌شوند", async () => {
      await selectThreshold(page, thresholdId);
      const state = await page.evaluate(registerState);
      assert(state.runs.length === 4, `displayed runs ${JSON.stringify(state.runs)}`);
      assert(state.runs.map((run) => run.level).join(",") === "Issue,Issue,Warning,Normal", `run order ${JSON.stringify(state.runs)}`);
      assert(state.history.length === 1 && state.history[0].includes("created"), `history ${JSON.stringify(state.history)}`);
      await capture(page, "07-runs-and-history");
      return { runs: state.runs.length, history: state.history };
    });

    await scenario("08", "ویرایش با نسخهٔ جاری ذخیره می‌شود و نوشتن کهنه ۴۰۹ برمی‌گرداند", async () => {
      await page.click(`[data-threshold-edit="${thresholdId}"]`);
      await page.waitForSelector("[data-threshold-form]", "edit threshold form");
      const form = await page.evaluate(registerState);
      assert(form.form?.readonly === true && form.form?.upper === "100", `edit form ${JSON.stringify(form.form)}`);
      await page.setInput('[data-threshold-form] input[name="threshold-upper"]', "2000");
      await page.click('[data-threshold-form] button[type="submit"]');
      await page.waitFor(
        `document.querySelector('[data-threshold-notice][data-state="ok"]')?.textContent?.includes("Threshold saved.") ?? false`,
        "threshold edit saved",
      );
      await waitSettled(page, "register settled after the edit save");
      let state = await page.evaluate(registerState);
      const row = state.thresholds.find((item) => item.id === thresholdId);
      assert(row?.bounds === "— / 2000", `edited row ${JSON.stringify(row)}`);
      const stored = await api(page, "GET", thresholdUrl(`/${encodeURIComponent(thresholdId)}`));
      assert(stored.body.revision === 2, `revision after edit ${stored.body.revision}`);
      const stale = await api(page, "PATCH", thresholdUrl(`/${encodeURIComponent(thresholdId)}`), {
        threshold_id: thresholdId,
        name: "E2E stale write",
        monitoring_subject: "cost",
        parameter: "expense_actual_total",
        currency: "USD",
        upper_threshold: "3000",
        warning_level: "10",
        issue_level: "50",
        status: "active",
        expected_revision: 1,
      });
      assert(stale.status === 409 && stale.body.code === "THRESHOLD_REVISION_CONFLICT", `stale write ${JSON.stringify(stale)}`);
      await capture(page, "08-edited-and-stale-conflict");
      return { row, staleStatus: stale.status };
    });

    await scenario("09", "صافی‌های موضوع، پارامتر، وضعیت و جستجو روی فهرست اعمال می‌شوند", async () => {
      await page.setSelect('select[name="threshold-subject-filter"]', "cost");
      await page.waitForSelector(`[data-threshold-row][data-threshold-id="${thresholdId}"]`, "filtered threshold row");
      await page.setSelect('select[name="threshold-parameter-filter"]', "expense_actual_total");
      await sleep(300);
      await page.setSelect('select[name="threshold-status-filter"]', "active");
      await sleep(300);
      await page.setInput('input[name="threshold-search-filter"]', "ceiling");
      await sleep(500);
      let state = await page.evaluate(registerState);
      assert(state.thresholds.length === 1 && state.thresholds[0].id === thresholdId, `filtered rows ${JSON.stringify(state.thresholds)}`);
      await page.setSelect('select[name="threshold-subject-filter"]', "quality");
      await sleep(500);
      state = await page.evaluate(registerState);
      assert(state.thresholds.length === 0, `quality filter rows ${JSON.stringify(state.thresholds)}`);
      assert(state.empty.some((text) => /No thresholds are stored/.test(text)), `filtered empty ${JSON.stringify(state.empty)}`);
      await capture(page, "09-filtered-register");
      await page.setSelect('select[name="threshold-subject-filter"]', "");
      await page.setInput('input[name="threshold-search-filter"]', "");
      await sleep(500);
      return { filtered: 1, empty: 0 };
    });

    await scenario("10", "پس از بارگذاری کامل صفحه، تعریف، اجراها و نسخه حفظ می‌شوند", async () => {
      await page.navigate(`${baseUrl}/app?project=preview-rps-01&view=visual`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace reload");
      await sleep(1200);
      await openThresholds(page);
      const state = await page.evaluate(registerState);
      const row = state.thresholds.find((item) => item.id === thresholdId);
      assert(row?.bounds === "— / 2000", `row after reload ${JSON.stringify(row)}`);
      await selectThreshold(page, thresholdId);
      const selected = await page.evaluate(registerState);
      assert(selected.runs.length === 4, `runs after reload ${JSON.stringify(selected.runs)}`);
      assert(selected.history.length === 2, `history after reload ${JSON.stringify(selected.history)}`);
      await capture(page, "10-persisted-after-reload");
      return { row, runs: selected.runs.length, history: selected.history.length };
    });

    // ---- matrix row 120: the Status-column disable/enable gesture ----

    await scenario("11", "دوبار کلیک واقعی روی ستون Status ویرایشگر را با Disabled/Enabled باز می‌کند", async () => {
      await selectThreshold(page, thresholdId);
      await realDoubleClickCell(page, `[data-threshold-row][data-threshold-id="${thresholdId}"] [data-threshold-status-cell]`);
      await page.waitFor(
        `(() => {
          const row = document.querySelector('[data-threshold-row][data-threshold-id="${thresholdId}"]');
          return Boolean(row?.querySelector("[data-threshold-status-editor]"));
        })()`,
        "status editor opened by the double-click",
        10000,
      );
      const state = await page.evaluate(registerState);
      const row = state.thresholds.find((item) => item.id === thresholdId);
      // Help 16907-16910: "double-click in the Status column and select Disabled
      // or Enabled" — the editor offers exactly these two words, in this order.
      assert(row?.editorOptions?.map((option) => option.text).join("|") === "Disabled|Enabled",
        `editor options ${JSON.stringify(row?.editorOptions)}`);
      assert(row.editorOptions.find((option) => option.selected)?.value === "active",
        `selected option ${JSON.stringify(row.editorOptions.find((option) => option.selected))}`);
      await capture(page, "11-status-editor-open");
      return { options: row.editorOptions };
    });

    await scenario("12", "انتخاب Disabled وضعیت را غیرفعال می‌کند و تاریخچه دست‌نخورده می‌ماند", async () => {
      await chooseStatusEditor(page, "ArrowUp");
      await page.waitFor(
        `(() => {
          const row = document.querySelector('[data-threshold-row][data-threshold-id="${thresholdId}"]');
          const text = (row?.querySelector("[data-threshold-status-cell]")?.textContent || "").trim();
          return text === "Disabled" ? true : false;
        })()`,
        "Disabled label after the editor choice",
        20000,
      );
      let state = await page.evaluate(registerState);
      let row = state.thresholds.find((item) => item.id === thresholdId);
      // Revision 1 was the create, 2 the scenario-08 edit; the Status editor's
      // PATCH carries that revision and lands the record on 3.
      assert(row.status === "Disabled" && row.wireStatus === "inactive" && row.wireRevision === "3",
        `disabled row ${JSON.stringify(row)}`);
      assert(state.monitor?.disabled === true, `monitor control ${JSON.stringify(state.monitor)}`);
      const stored = await api(page, "GET", thresholdUrl(`/${encodeURIComponent(thresholdId)}`));
      assert(stored.status === 200 && stored.body.status === "inactive" && stored.body.revision === 3,
        `stored disabled threshold ${JSON.stringify({ status: stored.body?.status, revision: stored.body?.revision })}`);
      // Help 16889-16890: "no issues are generated" while disabled. Decision D2
      // keeps the engine's refusal code instead of a silent skip; the served code
      // is recorded exactly as the engine answered.
      const refused = await api(page, "POST", thresholdUrl(`/${encodeURIComponent(thresholdId)}/monitor`), {});
      assert(refused.status === 400 && refused.body.code === "THRESHOLD_INACTIVE",
        `disabled monitor ${JSON.stringify(refused)}`);
      // The disable's own PATCH reloads runs and history fire-and-forget; read
      // them only once the window has delivered both.
      await waitSettled(page, "runs and history settled after the disable");
      state = await page.evaluate(registerState);
      assert(state.runs.length === 4, `runs recorded while disabled ${JSON.stringify(state.runs)}`);
      // The disable's own PATCH is an "updated" event (created + edit + disable = 3),
      // and it is appended to the history — nothing is lost while the threshold is
      // disabled: the runs and the generated issue stay listed.
      assert(state.history.length === 3, `history while disabled ${JSON.stringify(state.history)}`);
      const issues = await api(page, "GET", `/api/projects/${PROJECT}/p6/issues`);
      const ids = (issues.body.issues ?? []).map((item) => item.issue_id ?? item.issue?.issue_id);
      assert(ids.includes(`THR-${thresholdId}-R3`),
        `the generated issue vanished while disabled: ${JSON.stringify(ids)}`);
      await capture(page, "12-status-disabled");
      return { row, refused: refused.body, issues: ids };
    });

    await scenario("13", "پس از بارگذاری کامل پنجره، Disabled ذخیره‌شده می‌ماند", async () => {
      await page.navigate(`${baseUrl}/app?project=preview-rps-01&view=visual`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace reload");
      await sleep(1200);
      await openThresholds(page);
      const state = await page.evaluate(registerState);
      const row = state.thresholds.find((item) => item.id === thresholdId);
      assert(row?.status === "Disabled" && row?.wireStatus === "inactive",
        `row after reload ${JSON.stringify(row)}`);
      assert(state.monitor === null || state.monitor.disabled === true,
        `monitor control after reload ${JSON.stringify(state.monitor)}`);
      await capture(page, "13-disabled-after-reload");
      return { row };
    });

    await scenario("14", "انتخاب Enabled آستانه را دوباره فعال می‌کند و پایش از سر گرفته می‌شود", async () => {
      await selectThreshold(page, thresholdId);
      await realDoubleClickCell(page, `[data-threshold-row][data-threshold-id="${thresholdId}"] [data-threshold-status-cell]`);
      await page.waitFor(
        `(() => {
          const row = document.querySelector('[data-threshold-row][data-threshold-id="${thresholdId}"]');
          return Boolean(row?.querySelector("[data-threshold-status-editor]"));
        })()`,
        "status editor opened for re-enabling",
        10000,
      );
      await chooseStatusEditor(page, "ArrowDown");
      await page.waitFor(
        `(() => {
          const row = document.querySelector('[data-threshold-row][data-threshold-id="${thresholdId}"]');
          const text = (row?.querySelector("[data-threshold-status-cell]")?.textContent || "").trim();
          return text === "Enabled" ? true : false;
        })()`,
        "Enabled label after the editor choice",
        20000,
      );
      let state = await page.evaluate(registerState);
      let row = state.thresholds.find((item) => item.id === thresholdId);
      assert(row.status === "Enabled" && row.wireStatus === "active" && row.wireRevision === "4",
        `re-enabled row ${JSON.stringify(row)}`);
      assert(state.monitor?.disabled === false, `monitor control ${JSON.stringify(state.monitor)}`);
      // Monitoring resumes without recreating the threshold: the same row takes
      // run 5 (the upper bound is 2000 since scenario 08, so the level is Normal).
      await runMonitor(page, thresholdId, 5);
      state = await page.evaluate(registerState);
      assert(state.runs.length === 5, `runs after re-enable ${JSON.stringify(state.runs)}`);
      assert(state.runs[0].sequence === 5 && state.runs[0].level === "Normal", `resumed run ${JSON.stringify(state.runs[0])}`);
      const stored = await api(page, "GET", thresholdUrl(`/${encodeURIComponent(thresholdId)}`));
      assert(stored.body.status === "active" && stored.body.revision === 4,
        `stored re-enabled threshold ${JSON.stringify({ status: stored.body?.status, revision: stored.body?.revision })}`);
      await capture(page, "14-re-enabled-and-resumed");
      return { row, run: state.runs[0] };
    });

    await scenario("15", "نقش Viewer فقط می‌خواند: بدون کنترل نوشتن و پاسخ مستقیم 403", async () => {
      await loginAs(page, "Viewer");
      await openThresholds(page);
      await selectThreshold(page, thresholdId);
      const state = await page.evaluate(registerState);
      assert(state.thresholds.some((item) => item.id === thresholdId), `viewer register ${JSON.stringify(state.thresholds)}`);
      assert(!state.newThreshold, "viewer received the new threshold button");
      assert(state.thresholds.every((item) => !item.edit && !item.remove), "viewer received a threshold write action");
      assert(state.monitor === null, "viewer received the monitoring action");
      assert(state.thresholds.every((item) => item.editorOptions === null),
        "viewer received the Status editor on double-click cells");
      const denied = await api(page, "POST", thresholdUrl(), {
        threshold_id: `${thresholdId}-VIEWER`,
        name: "Viewer must not write",
        monitoring_subject: "cost",
        parameter: "expense_actual_total",
        currency: "USD",
        upper_threshold: "10",
      });
      assert(denied.status === 403 && denied.body.code === "THRESHOLD_PERMISSION_DENIED", `viewer create ${JSON.stringify(denied)}`);
      const deniedMonitor = await api(page, "POST", thresholdUrl(`/${encodeURIComponent(thresholdId)}/monitor`), {});
      assert(deniedMonitor.status === 403 && deniedMonitor.body.code === "THRESHOLD_PERMISSION_DENIED", `viewer monitor ${JSON.stringify(deniedMonitor)}`);
      await capture(page, "15-viewer-denied");
      return { createStatus: denied.status, monitorStatus: deniedMonitor.status };
    });

    await scenario("16", "فهرست آستانه در 1280×720 فارسی، راست‌به‌چپ و بدون بریدگی رندر می‌شود", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await loginAs(page, "Planner");
      await setLanguage(page, "fa");
      await openThresholds(page);
      await selectThreshold(page, thresholdId);
      const layout = await page.evaluate(`(() => {
        const rect = (element) => {
          if (!element) return null;
          const bounds = element.getBoundingClientRect();
          return { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height };
        };
        const page = document.querySelector("[data-thresholds-page]");
        return {
          innerWidth,
          innerHeight,
          direction: getComputedStyle(document.querySelector(".cp-workspace") || document.body).direction,
          heading: page?.querySelector(":scope > .cp-register-toolbar strong")?.textContent?.trim() ?? null,
          statusLabel: page?.querySelector("[data-threshold-status-cell]")?.textContent?.trim() ?? null,
          toolbar: rect(page?.querySelector(":scope > .cp-register-toolbar")),
          panel: rect(page),
          table: rect(page?.querySelector(".cp-table-scroll")),
          rows: page?.querySelectorAll("[data-threshold-row]").length ?? 0,
          runs: page?.querySelectorAll(".cp-threshold-runs tbody tr").length ?? 0,
        };
      })()`);
      assert(layout.direction === "rtl", `workspace direction ${layout.direction}`);
      assert(layout.heading === "آستانه‌های پروژه", `Persian threshold heading ${layout.heading}`);
      // D1 at the window, Persian side: the same wire code speaks فعال here.
      assert(layout.statusLabel === "فعال", `Persian status label ${layout.statusLabel}`);
      assert(layout.toolbar && layout.toolbar.width > 0, "the threshold toolbar has no layout box at 1280x720");
      assert(layout.table && layout.table.width > 0, "the threshold table has no layout box at 1280x720");
      assert(layout.rows === 1 && layout.runs === 5, `rows at 1280x720: ${layout.rows}/${layout.runs}`);
      assert(layout.toolbar.x >= 0 && layout.toolbar.x + layout.toolbar.width <= layout.innerWidth + 1, `toolbar overflows: ${JSON.stringify(layout.toolbar)}`);
      assert(layout.table.x >= 0 && layout.table.x + layout.table.width <= layout.innerWidth + 1, `table overflows: ${JSON.stringify(layout.table)}`);
      await capture(page, "16-thresholds-1280x720-fa");
      return layout;
    });

    await scenario("17", "حذف آستانه داده‌های تاریخی مسئلهٔ تولیدشده را هم پاک می‌کند و خواندن بعدی ۴۰۴ است", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
      await setLanguage(page, "en");
      await openThresholds(page);
      const before = await api(page, "GET", `/api/projects/${PROJECT}/p6/issues`);
      const beforeIds = (before.body.issues ?? []).map((item) => item.issue_id ?? item.issue?.issue_id);
      assert(beforeIds.includes(`THR-${thresholdId}-R3`), `generated issue missing before delete: ${JSON.stringify(beforeIds)}`);
      await page.click(`[data-threshold-delete="${thresholdId}"]`);
      await page.waitFor(
        `document.querySelector('[data-threshold-notice][data-state="ok"]')?.textContent?.includes("Threshold deleted.") ?? false`,
        "threshold deleted notice",
      );
      await waitSettled(page, "register settled after the delete");
      const state = await page.evaluate(registerState);
      assert(state.thresholds.length === 0, `thresholds after delete ${JSON.stringify(state.thresholds)}`);
      const gone = await api(page, "GET", thresholdUrl(`/${encodeURIComponent(thresholdId)}`));
      assert(gone.status === 404 && gone.body.code === "THRESHOLD_NOT_FOUND", `deleted read ${JSON.stringify(gone)}`);
      // Help 16900-16903: "If you delete a threshold, historical issue data are
      // also deleted" — the generated issue leaves the register with the row.
      const after = await api(page, "GET", `/api/projects/${PROJECT}/p6/issues`);
      const afterIds = (after.body.issues ?? []).map((item) => item.issue_id ?? item.issue?.issue_id);
      assert(!afterIds.includes(`THR-${thresholdId}-R3`),
        `the generated issue survives the threshold delete: ${JSON.stringify(afterIds)}`);
      await capture(page, "17-deleted-threshold");
      return { remaining: state.thresholds.length, readStatus: gone.status, issuesBefore: beforeIds, issuesAfter: afterIds };
    });

    assert(exceptions.length === 0, `uncaught page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
    assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
  } finally {
    if (witness) await witness.stop();
    report.finishedAt = new Date().toISOString();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "thresholds-v26.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "thresholds-v26.json"), JSON.stringify(report, null, 2));
    page.cdp.close();
    chrome.cdp.close();
    await chrome.stop();
  }

  const failed = scenarios.filter((item) => item.status !== "pass");
  log(`\nTHR002_PAGE_SUMMARY checks=${scenarios.length} passed=${scenarios.length - failed.length} failed=${failed.length}`);
  log(`testedCodeSha=${testedCodeSha} gitHead=${report.gitHead}`);
  log(`exceptions=${exceptions.length} consoleErrors=${consoleErrors.length} apiFailures=${apiFailures.length}`);
  if (failed.length) {
    process.exitCode = 1;
  }
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exit(1);
});
