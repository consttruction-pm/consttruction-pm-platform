#!/usr/bin/env node
/**
 * Browser E2E for the Version 26 project Import / Export window.
 *
 * It drives the real local full-stack preview on project preview-rps-01 with
 * headless Chrome through the DevTools protocol. Exports read the authoritative
 * activity, resource and risk repositories; imports validate and write the
 * resource master through the real HTTP routes and SQLite preview store. No
 * page fixture is injected and no API response is mocked.
 *
 * Scenarios cover the dataset catalogue and CSV export readback, dataset
 * switching, a valid resource preview with an enabled apply, an idempotent API
 * apply with replay and key-reuse conflict, row/field validation errors with a
 * blocked apply, duplicate/cycle rejection, viewer read-only authorization
 * with a direct 403, and the 1280x720 Persian right-to-left layout.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/exchange-v26.mjs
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
const outDir = join(artifactsDir, "exchange-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `exchange-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const crewId = `E2E-XCH-CREW-${stamp}`;
const childId = `E2E-XCH-CHILD-${stamp}`;
const duplicateId = `E2E-XCH-DUP-${stamp}`;
const idempotencyKey = `e2e-exchange-${stamp}`;
const CSV_HEADER =
  "resource_id,name,resource_type,parent_resource_id,calendar_id,default_units_per_time,unit_of_measure,email,is_active\n";
const csvRow = (...values) => `${values.join(",")}\n`;

const validCsv =
  CSV_HEADER +
  csvRow(crewId, "Exchange crew", "labor", "", "", "", "", "e2e.exchange@example.test", "true") +
  csvRow(childId, "Exchange child", "labor", crewId, "", "", "", "", "false");
const invalidCsv = CSV_HEADER + csvRow(duplicateId, "Bad row", "robot", "", "CAL-DOES-NOT-EXIST", "", "", "not-an-email", "maybe");

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const tabSettle = [];
let lastPersona = "none";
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

const pageState = `(() => {
  const page = document.querySelector("[data-exchange-page]");
  const text = (node) => (node?.textContent ?? "").trim();
  return {
    activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    direction: document.querySelector(".cp-workspace")?.getAttribute("dir") ?? null,
    heading: text(page?.querySelector(":scope > .cp-register-toolbar strong")),
    tabs: [...page?.querySelectorAll("[data-exchange-tab]") ?? []].map((tab) => ({
      key: tab.dataset.exchangeTab,
      selected: tab.getAttribute("aria-selected"),
      label: text(tab),
    })),
    activeTab: page?.querySelector("[data-exchange-body]")?.dataset.exchangeActiveTab ?? null,
    exportDataset: page?.querySelector("[data-exchange-dataset]")?.value ?? null,
    exportOptions: [...page?.querySelectorAll("[data-exchange-dataset] option") ?? []].map((option) => option.value),
    exportMeta: text(page?.querySelector("[data-exchange-export-meta]")),
    exportColumns: [...page?.querySelectorAll("[data-exchange-export-table] thead th") ?? []].map((cell) => text(cell)),
    exportRows: page?.querySelectorAll("[data-exchange-export-table] tbody tr").length ?? 0,
    hasDownload: Boolean(page?.querySelector('[data-exchange-action="download"]')),
    content: page?.querySelector("[data-exchange-content]")?.value ?? null,
    contentDisabled: Boolean(page?.querySelector("[data-exchange-content]")?.disabled),
    summary: (() => {
      const node = page?.querySelector("[data-exchange-import-summary]");
      return node
        ? { valid: node.dataset.valid, accepted: node.dataset.accepted, rejected: node.dataset.rejected }
        : null;
    })(),
    summaryText: text(page?.querySelector("[data-exchange-import-summary]")),
    errors: [...page?.querySelectorAll("[data-exchange-error-row]") ?? []].map((row) => ({
      row: row.dataset.row,
      field: row.dataset.field,
      code: row.dataset.code,
    })),
    applyDisabled: Boolean(page?.querySelector('[data-exchange-action="apply"]')?.disabled),
    runs: [...page?.querySelectorAll("[data-exchange-run-row]") ?? []].map((row) => ({
      id: row.dataset.runId,
      text: text(row),
    })),
    notice: page?.querySelector("[data-exchange-notice]")?.dataset.state ?? null,
    noticeText: text(page?.querySelector("[data-exchange-notice]")),
    bodyText: text(page),
  };
})()`;

async function capture(page, name) {
  const file = `exchange-v26/${name}.png`;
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
  await sleep(500);
}

async function openExchange(page) {
  await openMenu(page, "exchange", "[data-exchange-page] .cp-register-toolbar", "exchange panel");
  // The same settle the administration harness measured on this build: the window paints its strip only
  // after its reads land, and a cold preview leg took 13667 ms for the administrator's nineteen tabs and
  // eleven seconds for the Viewer's (administration-v26.mjs:200-217). This wait rode preview-e2e.mjs:5291's
  // default 20000 ms and lost that race as WAIT_TIMEOUT: exchange tabs settled on the Viewer leg, so the
  // budget is stated and every settle is timed into the artifact.
  const startedAt = Date.now();
  await page.waitFor(
    `(() => {
      const page = document.querySelector("[data-exchange-page]");
      return Boolean(page) && Boolean(page.querySelector("[data-exchange-tab]"));
    })()`,
    "exchange tabs settled",
    60000,
  );
  tabSettle.push({ persona: lastPersona, ms: Date.now() - startedAt });
  log(`Exchange strip settled for ${lastPersona} in ${Date.now() - startedAt} ms`);
  await sleep(400);
}

async function openTab(page, tab) {
  await page.click(`[data-exchange-tab="${tab}"]`);
  await page.waitFor(
    `document.querySelector("[data-exchange-page] [data-exchange-body]")?.dataset.exchangeActiveTab === ${JSON.stringify(tab)}`,
    `exchange ${tab} tab`,
  );
  await sleep(300);
}

async function exportDataset(page, dataset) {
  await page.setSelect("[data-exchange-dataset]", dataset);
  await page.click('[data-exchange-action="export"]');
  await page.waitFor(
    `Boolean(document.querySelector("[data-exchange-page] [data-exchange-export-table]"))`,
    `exported ${dataset} table`,
  );
  await sleep(400);
}

async function setContent(page, content) {
  await page.evaluate(`(() => {
    const textarea = document.querySelector("[data-exchange-content]");
    if (!textarea) return false;
    textarea.value = ${JSON.stringify(content)};
    textarea.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  })()`);
  await sleep(200);
}

async function validate(page) {
  await page.click('[data-exchange-action="validate"]');
  await page.waitFor(
    `Boolean(document.querySelector("[data-exchange-page] [data-exchange-import-summary]"))`,
    "import validation summary",
  );
  await sleep(400);
}

function exchangeUrl(suffix = "") {
  return `/api/projects/${PROJECT}/exchange${suffix}`;
}

async function api(page, method, path, body, headers = {}) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json", ...${JSON.stringify(headers)} },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json() };
  })()`, { awaitPromise: true });
}

async function loginAs(page, label) {
  lastPersona = label;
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
  await sleep(1200);
  await setLanguage(page, "en");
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
    contract: "cubi-exchange-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    crewId,
    childId,
    idempotencyKey,
    scenarios,
    screenshots,
    tabSettle,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, "Project administrator");
    await openExchange(page);

    await scenario("01", "کاتالوگ مجموعه‌های داده و خروجی منابع از مخزن مرجع خوانده می‌شود", async () => {
      const state = await page.evaluate(pageState);
      assert(state.heading === "Import / Export", `heading ${state.heading}`);
      assert(state.tabs.map((tab) => tab.key).join(",") === "export,import,history", `tabs ${JSON.stringify(state.tabs)}`);
      /* The export select is the server's own catalogue read back, not a count frozen in this file:
         the client fetches GET <exchange>/datasets (apps/web/src/workspace-exchange.ts:290), keeps the
         unfiltered reply as its export list and only filters `importable` for the import tab (:632,
         :650), so the seam this scenario guards is "the select mirrors the catalogue in the catalogue's
         order". The 2026-11-13 expectation of three datasets and the 2026-12-03 expectation of six were
         both snapshots of EXCHANGE_DATASETS at their date - src/construction_pm/exchange_application.py:322
         declares sixteen today - so the row went red when calendars, relationships, constraints and the
         code/udf/baseline/role sets shipped rather than when anything broke. The floor below keeps the
         mirror honest: an empty or truncated catalogue no longer satisfies the assertion by matching the
         select it is compared against. */
      const canonicalDatasets = ["activities", "resources", "risks", "wbs", "assignments", "costs"];
      const catalogue = await api(page, "GET", exchangeUrl("/datasets"));
      assert(catalogue.status === 200 && Array.isArray(catalogue.body.datasets),
        `catalogue ${JSON.stringify(catalogue).slice(0, 300)}`);
      const servedDatasets = catalogue.body.datasets.map((entry) => entry.dataset);
      assert(state.exportOptions.join(",") === servedDatasets.join(","),
        `select ${state.exportOptions.join(",")} versus catalogue ${servedDatasets.join(",")}`);
      assert(servedDatasets.length >= 16, `catalogue floor 16 datasets, measured ${servedDatasets.length}`);
      assert(new Set(servedDatasets).size === servedDatasets.length,
        `catalogue repeats a dataset: ${servedDatasets.join(",")}`);
      assert(canonicalDatasets.every((name) => servedDatasets.includes(name)),
        `cores missing ${canonicalDatasets.filter((name) => !servedDatasets.includes(name)).join(",")}`);

      await exportDataset(page, "resources");
      const exported = await page.evaluate(pageState);
      assert(exported.exportColumns[0] === "resource_id", `columns ${exported.exportColumns.join(",")}`);
      assert(exported.exportRows > 0, `exported rows ${exported.exportRows}`);
      assert(/\bRows: \d+/.test(exported.exportMeta) || /Rows/.test(exported.exportMeta), `meta ${exported.exportMeta}`);
      assert(exported.hasDownload, "download button missing");
      await capture(page, "01-resource-export");

      const direct = await api(page, "GET", exchangeUrl("/export?dataset=resources"));
      assert(direct.status === 200 && direct.body.contract_version === "p6-exchange-api.v1", `export api ${JSON.stringify(direct).slice(0, 300)}`);
      assert(direct.body.row_count === direct.body.content.split("\n").length - 2, `export row count ${direct.body.row_count}`);
      return { datasets: state.exportOptions, rowCount: direct.body.row_count };
    });

    await scenario("02", "خروجی فعالیت‌ها و ریسک‌ها ستون‌های قراردادی خود را دارند", async () => {
      await exportDataset(page, "activities");
      const activities = await page.evaluate(pageState);
      assert(activities.exportColumns.includes("activity_id"), `activity columns ${activities.exportColumns.join(",")}`);
      assert(activities.exportRows > 0, `activity rows ${activities.exportRows}`);

      await exportDataset(page, "risks");
      const risks = await page.evaluate(pageState);
      assert(risks.exportColumns.includes("score") && risks.exportColumns.includes("exposure"), `risk columns ${risks.exportColumns.join(",")}`);
      await capture(page, "02-activities-and-risks");
      return { activityRows: activities.exportRows, riskColumns: risks.exportColumns.length };
    });

    await scenario("03", "فایل معتبر منابع اعتبارسنجی می‌شود و اعمال برای نقش نویسنده فعال است", async () => {
      await openTab(page, "import");
      await setContent(page, validCsv);
      await validate(page);
      const state = await page.evaluate(pageState);
      assert(state.summary?.valid === "true", `summary ${JSON.stringify(state.summary)}`);
      assert(state.summary?.accepted === "2" && state.summary?.rejected === "0", `counts ${state.summaryText}`);
      assert(state.errors.length === 0, `unexpected errors ${JSON.stringify(state.errors)}`);
      assert(state.applyDisabled === false, "apply must be enabled for a valid file and a write role");
      await capture(page, "03-valid-preview");
      return { accepted: state.summary?.accepted, applyDisabled: state.applyDisabled };
    });

    await scenario("04", "اعمال ایدمپوتنت منابع را می‌نویسد، بازپخش همان اجرا را برمی‌گرداند و تاریخچه ثبت می‌شود", async () => {
      const applied = await api(page, "POST", exchangeUrl("/import"), {
        dataset: "resources",
        content: validCsv,
        idempotency_key: idempotencyKey,
      });
      assert(applied.status === 200 && applied.body.valid === true, `apply ${JSON.stringify(applied).slice(0, 400)}`);
      assert(applied.body.created.join(",") === `${crewId},${childId}`, `created ${JSON.stringify(applied.body.created)}`);
      assert(applied.body.replayed === false, `first apply replayed ${applied.body.replayed}`);

      const replay = await api(page, "POST", exchangeUrl("/import"), {
        dataset: "resources",
        content: validCsv,
        idempotency_key: idempotencyKey,
      });
      assert(replay.status === 200 && replay.body.replayed === true, `replay ${JSON.stringify(replay).slice(0, 300)}`);
      assert(replay.body.run_id === applied.body.run_id, `replay run ${replay.body.run_id} vs ${applied.body.run_id}`);

      const reuse = await api(page, "POST", exchangeUrl("/import"), {
        dataset: "resources",
        content: `${CSV_HEADER}E2E-XCH-OTHER-${stamp},Other,labor,,,,,true\n`,
        idempotency_key: idempotencyKey,
      });
      assert(reuse.status === 409 && reuse.body.code === "EXCHANGE_IDEMPOTENCY_KEY_REUSE", `reuse ${JSON.stringify(reuse).slice(0, 300)}`);

      const exported = await api(page, "GET", exchangeUrl("/export?dataset=resources"));
      assert(exported.body.content.includes(crewId) && exported.body.content.includes(childId), "applied resources are not in the export");

      await page.evaluate('document.querySelector(\'[data-exchange-page] [data-exchange-action="reload"]\').click()');
      await sleep(700);
      await openTab(page, "history");
      const state = await page.evaluate(pageState);
      const appliedRun = state.runs.find((run) => run.id === applied.body.run_id);
      assert(appliedRun, `run ${applied.body.run_id} missing from history: ${JSON.stringify(state.runs.slice(0, 3))}`);
      assert(state.runs.length >= 2, `history runs ${state.runs.length}`);
      assert(state.runs.some((run) => run.id === applied.body.run_id), "applied run is missing from the history table");
      await capture(page, "04-applied-and-history");
      return { runId: applied.body.run_id, runs: state.runs.length, reuseStatus: reuse.status };
    });

    await scenario("05", "فایل نامعتبر خطاهای ردیف و فیلد را نشان می‌دهد و اعمال را می‌بندد", async () => {
      await openTab(page, "import");
      await setContent(page, invalidCsv);
      await validate(page);
      const state = await page.evaluate(pageState);
      assert(state.summary?.valid === "false", `summary ${JSON.stringify(state.summary)}`);
      const codes = state.errors.map((error) => `${error.row}:${error.field}:${error.code}`);
      assert(codes.some((code) => code.includes("INVALID_RESOURCE_TYPE")), `type error ${codes.join(",")}`);
      assert(codes.some((code) => code.includes("RESOURCE_CALENDAR_NOT_FOUND")), `calendar error ${codes.join(",")}`);
      assert(codes.some((code) => code.includes("INVALID_RESOURCE_EMAIL")), `email error ${codes.join(",")}`);
      assert(codes.some((code) => code.includes("INVALID_RESOURCE_ACTIVE_FLAG")), `active error ${codes.join(",")}`);
      assert(state.applyDisabled === true, "apply must stay disabled for an invalid file");
      await capture(page, "05-invalid-preview");
      return { errors: state.errors.length };
    });

    await scenario("06", "شناسهٔ موجود و چرخهٔ سلسله‌مراتب پیش از نوشتن رد می‌شوند", async () => {
      const existing = await api(page, "POST", exchangeUrl("/import/preview"), {
        dataset: "resources",
        content: CSV_HEADER + csvRow(crewId, "Duplicate", "labor", "", "", "", "", "", "true"),
      });
      assert(existing.status === 200, `preview ${existing.status}`);
      assert(existing.body.errors.some((error) => error.code === "RESOURCE_ALREADY_EXISTS"), `existing ${JSON.stringify(existing.body.errors)}`);

      const cycle =
        CSV_HEADER +
        csvRow(`E2E-XCH-A-${stamp}`, "Cycle A", "labor", `E2E-XCH-B-${stamp}`, "", "", "", "", "true") +
        csvRow(`E2E-XCH-B-${stamp}`, "Cycle B", "labor", `E2E-XCH-A-${stamp}`, "", "", "", "", "true");
      const looped = await api(page, "POST", exchangeUrl("/import/preview"), {
        dataset: "resources",
        content: cycle,
      });
      assert(looped.status === 200, `cycle preview ${looped.status}`);
      assert(looped.body.errors.filter((error) => error.code === "RESOURCE_HIERARCHY_CYCLE").length === 2, `cycle errors ${JSON.stringify(looped.body.errors)}`);

      /* The read-only half of this scenario was a snapshot too. EXCHANGE_DATASETS
         (src/construction_pm/exchange_application.py:322-343) now marks all sixteen
         datasets importable - the backend contract test pins the same flag for risks
         at tests/test_exchange_api.py:119 - so the 400 EXCHANGE_DATASET_READ_ONLY the
         old expectation waited for cannot be reached through the dataset catalogue:
         the raise at exchange_application.py:3333 answers only a spec whose
         importable is false, and the one false left in the module belongs to
         WORKBOOK_READ_ONLY_SHEETS (:1950-1962), the whole-workbook sheet path, not a
         dataset. Two things replace the pinned name. The rule is read from the served
         catalogue, so the day a dataset turns read-only again the witness enforces
         the refusal instead of assuming the old one; and the negative control moves to
         what the route really does reject - an unknown dataset, EXCHANGE_DATASET_UNKNOWN
         at exchange_application.py:3331, which tests/test_exchange_api.py:173 pins. */
      const catalogueHere = await api(page, "GET", exchangeUrl("/datasets"));
      assert(catalogueHere.status === 200 && Array.isArray(catalogueHere.body.datasets),
        `catalogue ${JSON.stringify(catalogueHere).slice(0, 300)}`);
      for (const entry of catalogueHere.body.datasets.filter((d) => d.importable === false)) {
        const refused = await api(page, "POST", exchangeUrl("/import/preview"), {
          dataset: entry.dataset,
          content: "risk_id\nR1\n",
        });
        assert(refused.status === 400 && refused.body.code === "EXCHANGE_DATASET_READ_ONLY",
          `catalogue says ${entry.dataset} is not importable, preview answered ${refused.status}`);
      }
      const risksWritable = await api(page, "POST", exchangeUrl("/import/preview"), {
        dataset: "risks",
        content: "risk_id\nR1\n",
      });
      assert(risksWritable.status === 200 && risksWritable.body.code !== "EXCHANGE_DATASET_READ_ONLY", `importable risks ${JSON.stringify(risksWritable).slice(0, 200)}`);
      const activitiesWritable = await api(page, "POST", exchangeUrl("/import/preview"), {
        dataset: "activities",
        content: "activity_id\nA1\n",
      });
      assert(activitiesWritable.status === 200 && activitiesWritable.body.code !== "EXCHANGE_DATASET_READ_ONLY", `importable activities ${JSON.stringify(activitiesWritable).slice(0, 200)}`);
      const unknown = await api(page, "POST", exchangeUrl("/import/preview"), {
        dataset: "e2e-not-a-dataset",
        content: "activity_id\nA1\n",
      });
      assert(unknown.status === 400 && unknown.body.code === "EXCHANGE_DATASET_UNKNOWN", `unknown dataset ${JSON.stringify(unknown).slice(0, 200)}`);
      await openTab(page, "export");
      await capture(page, "06-rejected-previews");
      return { existingRejected: true, cycleErrors: looped.body.errors.length, readOnlyDatasets: catalogueHere.body.datasets.filter((d) => d.importable === false).length };
    });

    await scenario("07", "بازبین خروجی و اعتبارسنجی می‌گیرد اما اعمال مستقیم ۴۰۳ است", async () => {
      await loginAs(page, "Viewer");
      await openExchange(page);
      await exportDataset(page, "resources");
      const state = await page.evaluate(pageState);
      assert(state.exportRows > 0, `viewer export rows ${state.exportRows}`);

      await openTab(page, "import");
      const importState = await page.evaluate(pageState);
      assert(importState.contentDisabled, "viewer content editor must be disabled");
      assert(importState.applyDisabled, "viewer apply must be disabled");

      const denied = await api(page, "POST", exchangeUrl("/import"), {
        dataset: "resources",
        content: CSV_HEADER + csvRow(`E2E-XCH-DENIED-${stamp}`, "Denied", "labor", "", "", "", "", "", "true"),
        idempotency_key: `e2e-denied-${stamp}`,
      });
      assert(denied.status === 403 && denied.body.code === "EXCHANGE_PERMISSION_DENIED", `viewer apply ${JSON.stringify(denied).slice(0, 300)}`);
      await capture(page, "07-viewer-read-only");
      return { exportRows: state.exportRows, deniedStatus: denied.status };
    });

    await scenario("08", "چیدمان فارسی راست‌به‌چپ در ۱۲۸۰×۷۲۰ بدون نشان تجاری بیرونی", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await setLanguage(page, "fa");
      await openExchange(page);
      const state = await page.evaluate(pageState);
      assert(state.direction === "rtl", `direction ${state.direction}`);
      assert(state.heading === "ورود / خروجی", `Persian heading ${state.heading}`);
      assert(state.tabs.map((tab) => tab.label).join(",") === "خروجی,ورود,تاریخچهٔ ورود", `Persian tabs ${JSON.stringify(state.tabs.map((tab) => tab.label))}`);
      assert(!/oracle|primavera|\bp6\b/i.test(state.bodyText), "exchange surface leaks third-party branding");
      await capture(page, "08-persian-rtl");
      return { direction: state.direction, heading: state.heading };
    });

    report.status = "pass";
    report.scenarioCount = scenarios.length;
  } catch (error) {
    report.status = "fail";
    report.error = String(error && error.stack ? error.stack : error);
    // An abort is a scenario of its own. Without it the stamp below sees only the checks that did
    // run and reports a green artifact for a run that never finished.
    scenarios.push({ id: "exchange-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: report.error });
    throw error;
  } finally {
    if (witness) await witness.stop();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(evidenceDir, "exchange-v26.json"), `${JSON.stringify(report, null, 2)}\n`);
    copyFileSync(join(evidenceDir, "exchange-v26.json"), join(outDir, "exchange-v26.json"));
    log(`\nEvidence: ${evidenceDir}`);
    log(`Scenarios: ${scenarios.filter((item) => item.status === "pass").length}/${scenarios.length} passed`);
    try {
      await chrome.stop();
    } catch {
      // The browser is already gone; the evidence file is what matters.
    }
  }
}

main().catch((error) => {
  process.stderr.write(`\nFAILED: ${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
