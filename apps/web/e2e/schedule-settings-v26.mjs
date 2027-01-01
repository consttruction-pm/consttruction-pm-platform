#!/usr/bin/env node
/**
 * SCH-001 browser acceptance: the Schedule window's typed settings form, option
 * persistence through the revision-guarded settings contract, and the bound
 * snapshot identity.
 *
 * Everything is asserted against the real full-stack preview. The settings form
 * is generated from the same ScheduleOptions schema persistence uses, so the
 * harness reads the rendered controls, saves typed options and the Data Date
 * through the real form, reads them back from the settings API, publishes a
 * schedule before and after the change and compares the two snapshot hashes.
 * Typed Jalali entry is exercised on the same form: an impossible date fails
 * closed without persistence and a valid one is stored as its canonical ISO date.
 * Scenario 06b drives Help's "Ignore Other Project Relationships" checkbox through
 * that form: the tick persists, Calculate still publishes a snapshot, and the result
 * table prints the same rows it printed unticked, so the documented option is shown to
 * be a routing instruction rather than a switch that stops the schedule.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/schedule-settings-v26.mjs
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
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-14";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "schedule-settings-v26");
const evidenceDir = join(
  artifactsDir, "..", "..", "..", "..",
  "docs", "workspace", "evidence", `schedule-settings-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const SETTINGS_PATH = `/api/projects/${PROJECT}/p6/schedule/settings`;

const scenarios = [];
let report = null;
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const writes = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  const started = Date.now();
  try {
    const details = (await body()) ?? {};
    scenarios.push({ id, name, status: "pass", at: new Date().toISOString(), durationMs: Date.now() - started, details });
    log(`  PASS ${id}. ${name}`);
    return details;
  } catch (error) {
    scenarios.push({ id, name, status: "fail", at: new Date().toISOString(), durationMs: Date.now() - started, error: String(error?.message ?? error) });
    log(`  FAIL ${id}. ${name}: ${error?.message ?? error}`);
    throw error;
  }
}

async function capture(page, name) {
  const file = `schedule-settings-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function api(page, method, path) {
  return page.evaluate(
    `(async () => {
      const response = await fetch(${JSON.stringify(path)}, {
        method: ${JSON.stringify(method)},
        headers: { "Content-Type": "application/json" },
      });
      return { status: response.status, body: await response.json().catch(() => null) };
    })()`,
    { awaitPromise: true },
  );
}

async function getSettings(page) {
  const response = await api(page, "GET", SETTINGS_PATH);
  assert(response.status === 200, `GET ${SETTINGS_PATH} returned ${response.status}`);
  return response.body;
}

async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate(`(async () => { await fetch("/preview/logout", { method: "POST", redirect: "manual" }); })()`, { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 30000);
  await sleep(800);
}

async function openSchedule(page) {
  await page.evaluate(`(() => { document.querySelector("[data-context-menu-portal]")?.remove(); })()`);
  /* The schedule settings panels (#cp-schedule-options / #cp-schedule-run) live inside the Tools drawer
     (cp-p6-tools-drawer), which starts hidden; open it first so the form is really on screen, not a hidden
     DOM node whose handlers still answer programmatic events. */
  const drawerVisibleExpr = `(() => {
    const drawer = document.querySelector("[data-tools-drawer]");
    if (!drawer || drawer.hasAttribute("hidden")) return false;
    const rect = drawer.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  })()`;
  const openToolsDrawer = async () => {
    if (await page.evaluate(drawerVisibleExpr)) return;
    const clickedTools = await page.evaluate(`(() => {
      const buttons = [...document.querySelectorAll('[data-rail-action="tools"]')];
      const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(clickedTools, "Tools rail action is missing");
    await page.waitFor(drawerVisibleExpr, "visible Tools drawer", 10000);
    await sleep(200);
  };
  const clickMenu = async () => {
    /* The classic workspace rail carries data-menu; the desktop shell rail carries data-desktop-window.
       Every visible candidate is clicked; activation is idempotent (activateWindow never toggles). */
    const clicked = await page.evaluate(`(() => {
      let count = 0;
      for (const selector of ['[data-menu="schedule"]', '[data-desktop-window="schedule"]']) {
        for (const entry of document.querySelectorAll(selector)) {
          if (entry.getClientRects().length > 0) { entry.click(); count += 1; }
        }
      }
      return count;
    })()`);
    assert(clicked > 0, "Schedule navigation button is missing");
  };
  const visibleExpr = `(() => {
    const form = document.querySelector("[data-schedule-settings-form]");
    if (!form) return false;
    const rect = form.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  })()`;
  /* Activating the window re-renders the workspace (which re-creates the drawer hidden), so the drawer is
     opened AFTER the menu click, never before it. */
  const activateAndOpen = async () => {
    await clickMenu();
    await sleep(400);
    await openToolsDrawer();
  };
  if (await page.evaluate(visibleExpr)) { await sleep(150); return; }
  await activateAndOpen();
  if (await page.evaluate(visibleExpr)) { await sleep(200); return; }
  await sleep(600);
  await activateAndOpen();
  await page.waitFor(visibleExpr, "visible schedule settings form after retry", 10000);
  await sleep(300);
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
  await page.waitFor(`document.documentElement.lang === ${JSON.stringify(locale)}`, `${locale} language`, 15000);
  await sleep(700);
}

async function readForm(page) {
  return page.evaluate(`(() => {
    const form = document.querySelector("[data-schedule-settings-form]");
    if (!form) return null;
    const value = (name) => form.elements.namedItem(name)?.value ?? null;
    const opt = (name) => {
      const element = form.querySelector('[data-option="' + name + '"]');
      if (!element) return null;
      return element.type === "checkbox" ? Boolean(element.checked) : element.value;
    };
    const start = form.elements.namedItem("project_start");
    const calendar = form.elements.namedItem("calendar_ref");
    const selected = calendar?.selectedOptions?.[0];
    return {
      revision: Number(value("record_revision") ?? -1),
      mode: value("mode"),
      calendar_system: value("calendar_system"),
      project_start: value("project_start"),
      project_start_type: start?.type ?? null,
      project_start_iso: start?.dataset?.iso ?? null,
      project_finish: value("project_finish"),
      priority: value("project_leveling_priority"),
      calendar_selected: selected?.textContent?.trim() ?? null,
      calendar_options: calendar ? Array.from(calendar.options).map((option) => option.textContent.trim()) : [],
      option_controls: form.querySelectorAll("[data-option]").length,
      has_data_date: Boolean(form.querySelector('[data-option="data_date"]')),
      has_max_float_paths: Boolean(form.querySelector('[data-option="maximum_multiple_float_paths"]')),
      has_min_float: Boolean(form.querySelector('[data-option="min_float_to_preserve"]')),
      max_float_paths: opt("maximum_multiple_float_paths"),
      min_float: opt("min_float_to_preserve"),
      data_date: opt("data_date"),
      ignore_other_projects: opt("ignore_other_project_relationships"),
    };
  })()`);
}

async function submitSettings(page) {
  await page.click('[data-schedule-settings-form] button[type="submit"]');
  await page.waitFor(
    `(() => {
       const text = (document.querySelector("[data-settings-status]")?.textContent ?? "").trim();
       return text === "Settings saved." || text.includes("INVALID_") || text.includes("Save failed");
     })()`,
    "settings save status",
    20000,
  );
  return page.evaluate(`(document.querySelector("[data-settings-status]")?.textContent ?? "").trim()`);
}

async function runSchedule(page) {
  const previous = await page.evaluate(
    `document.querySelector(".cp-schedule-result-meta code")?.textContent?.trim() ?? ""`,
  );
  await page.click("[data-run-schedule]");
  await page.waitFor(
    `(() => {
       const meta = document.querySelector(".cp-schedule-result-meta code")?.textContent?.trim() ?? "";
       const rows = document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length;
       return rows > 0 && meta.length >= 16 && meta !== ${JSON.stringify(previous)};
     })()`,
    "schedule snapshot result",
    90000,
  );
  return page.evaluate(`(() => ({
    rows: document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length,
    hash: document.querySelector(".cp-schedule-result-meta code")?.textContent?.trim() ?? "",
  }))()`);
}

/* The published dates the result table actually prints, as one array per row. Two runs are compared
   with this rather than with their snapshot hashes: the hash is supposed to change when a stored
   option changes, and the dates are supposed not to. */
async function readResultRows(page) {
  return page.evaluate(`(() => {
    const table = document.querySelector("[data-run-results] .cp-schedule-result-table");
    if (!table) return null;
    return {
      header: Array.from(table.querySelectorAll("thead th")).map((cell) => cell.textContent.trim()),
      rows: Array.from(table.querySelectorAll("tbody tr")).map((row) =>
        Array.from(row.children).map((cell) => cell.textContent.trim())),
    };
  })()`);
}

/* A run the engine refuses never reaches the hash wait, so a bare timeout would hide the served
   sentence. Read the status line out of the panel, then replay the panel's own two requests in the
   page so the failure names the code the API answered with. The route wraps a calculation refusal as
   {"error":{...}} rather than a top-level code, which is all the panel can print (client.ts:163
   falls back to API_ERROR for that shape), so without this replay the witness reports a symbol
   instead of a cause. */
async function servedCalculateFailure(page) {
  return page.evaluate(
    `(async () => {
      const settings = await fetch(${JSON.stringify(SETTINGS_PATH)}).then((r) => r.json());
      const session = await fetch("/api/session").then((r) => r.json());
      const published = await fetch(${JSON.stringify(`/api/projects/${PROJECT}/p6/schedule/snapshots`)}, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          contract_version: "p6-schedule-snapshot-api.v1",
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        }),
      });
      const snapshot = await published.json().catch(() => null);
      const query = await fetch("/api/v1/schedule/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          contract_version: "schedule-query.v1",
          query_id: "schedule-settings-v26-witness-diagnostic",
          scope: settings.scope,
          requested_by: session.user_id,
          query_text: "Show calculated schedule facts for this saved project snapshot.",
          kind: "fact",
          language: "en",
          constraints: { snapshot_id: snapshot?.snapshot_id ?? null },
        }),
      });
      const body = await query.json().catch(() => null);
      return {
        snapshot_status: published.status,
        query_status: query.status,
        code: body?.error?.code ?? body?.code ?? null,
        detail: body?.error?.detail ?? body?.error?.message ?? body?.detail ?? null,
      };
    })()`,
    { awaitPromise: true },
  );
}

async function calculate(page, label) {
  try {
    return await runSchedule(page);
  } catch (error) {
    const reason = await page.evaluate(`(document.querySelector("[data-run-status]")?.textContent ?? "").trim()`);
    let served = null;
    try {
      served = await servedCalculateFailure(page);
    } catch (diagnosticError) {
      served = { code: "DIAGNOSTIC_REPLAY_FAILED", detail: String(diagnosticError?.message ?? diagnosticError) };
    }
    throw new Error(`${label}: Calculate produced no snapshot (${error?.message ?? error})${
      reason ? ` — the panel reads ${JSON.stringify(reason)}` : ""}${
      served ? ` — the served API answered ${JSON.stringify(served)}` : ""}`);
  }
}

async function reloadWorkspace(page) {
  await page.navigate(`${baseUrl}/app?view=live`, "#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
  await sleep(700);
  const picker = await page.evaluate(`Boolean(document.querySelector('[data-project-id="${PROJECT}"]'))`);
  if (picker) {
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after project open", 30000);
    await sleep(600);
  }
  await openSchedule(page);
}

function writeReport() {
  stampWitnessReport(report, scenarios);
  const json = JSON.stringify(report, null, 2);
  writeFileSync(join(outDir, "schedule-settings-v26.json"), json);
  writeFileSync(join(evidenceDir, "schedule-settings-v26.json"), json);
}

async function main() {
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
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (url.includes("/api/") && params.request.method !== "GET") {
      writes.push({ method: params.request.method, url: url.replace(baseUrl, "") });
    }
  });

  report = {
    contract: "cubi-schedule-settings-v26.v1",
    testedCodeSha,
    gitHead: gitHead(),
    evidenceCommitSha,
    baseUrl,
    startedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    writes,
  };

  const original = { max_float_paths: null, min_float: null, data_date: null, options: null };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await loginAs(page, "Project administrator");
    await setLanguage(page, "en");

    await scenario("01", "The Schedule window renders the typed settings form from the stored schedule settings", async () => {
      await openSchedule(page);
      const form = await readForm(page);
      assert(form, "the schedule settings form is missing");
      const stored = await getSettings(page);
      assert(form.mode === "DATE_BASED", `fixture mode is ${form.mode}`);
      assert(form.project_start === "2026-09-21", `project start control reads ${form.project_start}`);
      assert(form.calendar_system === "gregorian", `calendar system control reads ${form.calendar_system}`);
      assert(form.priority === "10", `leveling priority control reads ${form.priority}`);
      assert(
        form.calendar_options.some((option) => option.includes("CUBI-RPS-CAL")),
        `the project calendar catalogue does not carry the persisted calendar: ${JSON.stringify(form.calendar_options)}`,
      );
      assert(form.has_max_float_paths && form.has_min_float && form.has_data_date,
        "typed option controls for maximum_multiple_float_paths, min_float_to_preserve and data_date must be rendered");
      const schemaKeys = Object.keys(stored.schedule_options ?? {});
      assert(form.option_controls === schemaKeys.length,
        `the form renders ${form.option_controls} typed option controls for a ${schemaKeys.length}-field schema`);
      original.max_float_paths = form.max_float_paths;
      original.min_float = form.min_float;
      original.data_date = form.data_date;
      original.options = stored.schedule_options ?? {};
      await capture(page, "01-schedule-settings-form");
      return { revision: form.revision, option_controls: form.option_controls, schema_fields: schemaKeys.length,
        calendar_selected: form.calendar_selected, priority: form.priority };
    });

    const baseline = await scenario("02", "Publishing the schedule produces an authoritative snapshot hash", async () => {
      const run = await runSchedule(page);
      await capture(page, "02-schedule-snapshot-before");
      return run;
    });

    const saved = await scenario("03", "Saving typed options and the Data Date persists through the revision-guarded contract", async () => {
      const before = await readForm(page);
      await page.setInput('[data-option="maximum_multiple_float_paths"]', "3");
      await page.setInput('[data-option="min_float_to_preserve"]', "2");
      await page.setInput('[data-option="data_date"]', "2026-09-28");
      await page.scrollTo("#cp-schedule-options");
      const status = await submitSettings(page);
      assert(status === "Settings saved.", `settings save status was ${JSON.stringify(status)}`);
      const after = await readForm(page);
      assert(after.revision > before.revision, `settings revision did not advance: ${before.revision} -> ${after.revision}`);
      const stored = await getSettings(page);
      assert(stored.schedule_options.maximum_multiple_float_paths === 3 &&
        stored.schedule_options.min_float_to_preserve === 2 &&
        stored.schedule_options.data_date === "2026-09-28",
        `typed options read back as ${JSON.stringify(stored.schedule_options)}`);
      await capture(page, "03-typed-options-saved");
      return { before: before.revision, after: after.revision, revision: stored.record_revision,
        max_float_paths: stored.schedule_options.maximum_multiple_float_paths,
        min_float: stored.schedule_options.min_float_to_preserve,
        data_date: stored.schedule_options.data_date };
    });

    await scenario("04", "The next published snapshot hash changes after the options change", async () => {
      const run = await runSchedule(page);
      assert(run.hash !== baseline.hash, `snapshot hash did not change: ${run.hash}`);
      await capture(page, "04-schedule-snapshot-after");
      return { baseline: baseline.hash, changed: run.hash, rows: run.rows };
    });

    await scenario("05", "A full reload re-reads the persisted typed options and Data Date", async () => {
      await reloadWorkspace(page);
      const form = await readForm(page);
      assert(form.max_float_paths === "3" && form.min_float === "2" && form.data_date === "2026-09-28",
        `reloaded controls read ${JSON.stringify({ max: form.max_float_paths, min: form.min_float, data_date: form.data_date })}`);
      assert(form.revision === saved.revision, `reloaded revision ${form.revision} vs saved ${saved.revision}`);
      await capture(page, "05-reloaded");
      return { revision: form.revision, max_float_paths: form.max_float_paths, min_float: form.min_float, data_date: form.data_date };
    });

    await scenario("06", "Typed Jalali entry converts to the canonical Gregorian date and fails closed", async () => {
      const storedBefore = await getSettings(page);
      await page.setSelect('select[name="calendar_system"]', "jalali");
      await page.waitFor(
        `(() => {
           const input = document.querySelector('[data-schedule-settings-form] input[name="project_start"]');
           return input?.type === "text" && input?.value === "1405/06/30";
         })()`,
        "typed Jalali project start control",
        15000,
      );
      await page.setInput('[data-schedule-settings-form] input[name="project_start"]', "1405/13/01");
      const refused = await submitSettings(page);
      assert(refused.includes("INVALID_PROJECT_START"), `impossible Jalali date status was ${JSON.stringify(refused)}`);
      const storedRefused = await getSettings(page);
      assert(storedRefused.project_start === storedBefore.project_start,
        `an impossible Jalali date changed the stored start: ${storedRefused.project_start}`);
      await page.setSelect('select[name="calendar_system"]', "gregorian");
      await page.waitFor(
        `(() => {
           const input = document.querySelector('[data-schedule-settings-form] input[name="project_start"]');
           return input?.type === "date" && input?.value === "";
         })()`,
        "invalid Jalali entry must not resurrect the previous Gregorian date",
        15000,
      );
      await page.setSelect('select[name="calendar_system"]', "jalali");
      await page.waitFor(
        `(() => {
           const input = document.querySelector('[data-schedule-settings-form] input[name="project_start"]');
           return input?.type === "text" && input?.value === "";
         })()`,
        "Jalali control stays unresolved after the invalid entry",
        15000,
      );
      await page.setInput('[data-schedule-settings-form] input[name="project_start"]', "۱۴۰۵/۰۶/۳۰");
      const ok = await submitSettings(page);
      assert(ok === "Settings saved.", `valid Jalali save status was ${JSON.stringify(ok)}`);
      const storedSaved = await getSettings(page);
      assert(storedSaved.project_start === "2026-09-21",
        `a typed Jalali date did not persist as its canonical Gregorian date: ${storedSaved.project_start}`);
      const savedSystem = storedSaved.project_calendar?.system ?? storedSaved.project_calendar_system;
      assert(savedSystem === "jalali", `the Jalali calendar system did not persist: ${savedSystem}`);
      const jalaliRevision = Number(storedSaved.record_revision);
      await page.setSelect('select[name="calendar_system"]', "gregorian");
      await page.waitFor(
        `(() => {
           const input = document.querySelector('[data-schedule-settings-form] input[name="project_start"]');
           return input?.type === "date" && input?.value === "2026-09-21";
         })()`,
        "Gregorian date restored after the Jalali round-trip",
        15000,
      );
      const status = await submitSettings(page);
      assert(status === "Settings saved.", `restore save status was ${JSON.stringify(status)}`);
      const restored = await getSettings(page);
      const restoredRevision = Number(restored.record_revision);
      assert(restoredRevision > jalaliRevision, `restored settings revision ${restoredRevision} did not advance past ${jalaliRevision}`);
      const restoredSystem = restored.project_calendar?.system ?? restored.project_calendar_system;
      assert(restoredSystem === "gregorian", `the Gregorian calendar system was not restored: ${restoredSystem}`);
      await capture(page, "06-jalali-round-trip");
      return { invalid_status: refused, persisted_iso: storedSaved.project_start, persisted_system: savedSystem,
        restored_system: restoredSystem, jalali_revision: jalaliRevision, restored_revision: restoredRevision };
    });

    await scenario("06b", "The documented Ignore other-project relationships checkbox calculates and moves no date", async () => {
      /* Help G57535-02 ch.13 "Working with multiple projects", printed p. 4 of 18
         (docs/reference/help/engineering-v26/pages.txt:27364-27366) says relationships between
         activities in different projects exist and that scheduling behaves the same in single-project
         and multiproject mode. The checkbox is the user's instruction not to let other-project edges
         drive this project's dates, which is what a single project's calculation does anyway. Before
         this fix the flag reached schedule() untouched and the engine refused it outright
         (src/construction_pm/scheduling/schedule.py:1019), so ticking it stopped every calculation for
         that project -- a documented control that bricked the feature it belongs to. */
      const box = await page.evaluate(`(() => {
        const element = document.querySelector('[data-schedule-settings-form] [data-option="ignore_other_project_relationships"]');
        if (!element) return { present: false };
        return {
          present: true,
          type: element.type,
          checked: element.checked,
          label: (element.closest("label")?.querySelector("span")?.textContent ?? "").trim(),
        };
      })()`);
      assert(box.present && box.type === "checkbox",
        `the settings form does not render the documented checkbox: ${JSON.stringify(box)}`);
      const storedOff = await getSettings(page);
      assert(storedOff.schedule_options.ignore_other_project_relationships !== true,
        "the stored record already has the flag on, so this scenario would have no off run to compare with");

      const off = await calculate(page, "checkbox unticked");
      const offRows = await readResultRows(page);
      assert(offRows && offRows.rows.length === off.rows && off.rows > 0,
        `the unticked run printed ${offRows?.rows.length} rows for ${off.rows}`);

      const ticked = await page.evaluate(`(() => {
        const element = document.querySelector('[data-schedule-settings-form] [data-option="ignore_other_project_relationships"]');
        if (!element) return "missing";
        element.checked = true;
        element.dispatchEvent(new Event("change", { bubbles: true }));
        return element.checked ? "checked" : "still-unticked";
      })()`);
      assert(ticked === "checked", `the checkbox did not accept the tick: ${ticked}`);
      const onSave = await submitSettings(page);
      assert(onSave === "Settings saved.", `saving the checkbox returned ${JSON.stringify(onSave)}`);
      const storedOn = await getSettings(page);
      assert(storedOn.schedule_options.ignore_other_project_relationships === true,
        `the checkbox did not persist: ${JSON.stringify(storedOn.schedule_options)}`);

      const on = await calculate(page, "checkbox ticked");
      const onRows = await readResultRows(page);
      assert(onRows && onRows.rows.length === on.rows && on.rows > 0,
        `the ticked run printed ${onRows?.rows.length} rows for ${on.rows}`);
      assert(JSON.stringify(onRows.header) === JSON.stringify(offRows.header),
        `the ticked run changed the result columns: ${JSON.stringify(offRows.header)} -> ${JSON.stringify(onRows.header)}`);
      const firstMove = offRows.rows.findIndex((row, index) => JSON.stringify(row) !== JSON.stringify(onRows.rows[index]));
      assert(firstMove === -1,
        `honouring the checkbox moved a date the snapshot already owned: unticked ${JSON.stringify(offRows.rows[firstMove])} vs ticked ${JSON.stringify(onRows.rows[firstMove])}`);
      await capture(page, "06b-ignore-other-relationships-ticked");

      /* Untick again so scenario 07 finds the record it pinned, and so the stored setting is not
         left on a project whose witness ran through it. */
      const unticked = await page.evaluate(`(() => {
        const element = document.querySelector('[data-schedule-settings-form] [data-option="ignore_other_project_relationships"]');
        if (!element) return "missing";
        element.checked = false;
        element.dispatchEvent(new Event("change", { bubbles: true }));
        return element.checked ? "still-ticked" : "unticked";
      })()`);
      assert(unticked === "unticked", `the checkbox did not clear: ${unticked}`);
      const offSave = await submitSettings(page);
      assert(offSave === "Settings saved.", `restoring the checkbox returned ${JSON.stringify(offSave)}`);
      const storedRestored = await getSettings(page);
      assert(storedRestored.schedule_options.ignore_other_project_relationships === false,
        `the flag is still stored after the restore save: ${JSON.stringify(storedRestored.schedule_options)}`);
      return {
        label: box.label, rows: on.rows, columns: onRows.header.length,
        unticked_hash: off.hash, ticked_hash: on.hash, dates_identical: firstMove === -1,
        off_revision: storedOff.record_revision, on_revision: storedOn.record_revision,
        restored_revision: storedRestored.record_revision,
      };
    });

    await scenario("07", "Restoring the original typed options leaves the stored record intact", async () => {
      if (original.max_float_paths !== null) {
        await page.setInput('[data-option="maximum_multiple_float_paths"]', String(original.options?.maximum_multiple_float_paths ?? original.max_float_paths));
      }
      if (original.min_float !== null) {
        await page.setInput('[data-option="min_float_to_preserve"]', String(original.options?.min_float_to_preserve ?? original.min_float));
      }
      if (original.data_date !== null) {
        await page.setInput('[data-option="data_date"]', String(original.options?.data_date ?? original.data_date));
      }
      const status = await submitSettings(page);
      assert(status === "Settings saved.", `restore status was ${JSON.stringify(status)}`);
      const stored = await getSettings(page);
      assert(String(stored.schedule_options.maximum_multiple_float_paths) === String(original.options?.maximum_multiple_float_paths ?? original.max_float_paths) &&
        String(stored.schedule_options.min_float_to_preserve) === String(original.options?.min_float_to_preserve ?? original.min_float) &&
        String(stored.schedule_options.data_date) === String(original.options?.data_date ?? original.data_date),
        `restored options read back as ${JSON.stringify(stored.schedule_options)}`);
      return { max_float_paths: stored.schedule_options.maximum_multiple_float_paths,
        min_float: stored.schedule_options.min_float_to_preserve, data_date: stored.schedule_options.data_date };
    });

    await scenario("08", "Persian RTL renders the Schedule settings form at 1280x720 without overflow", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await sleep(400);
      await setLanguage(page, "fa");
      await sleep(1200);
      await openSchedule(page);
      const layout = await page.evaluate(`(() => {
        const form = document.querySelector("[data-schedule-settings-form]");
        const box = form ? form.getBoundingClientRect() : null;
        return {
          dir: document.documentElement.dir,
          lang: document.documentElement.lang,
          hasForm: Boolean(form),
          width: Math.round(box?.width ?? 0),
          overflow: document.documentElement.scrollWidth > window.innerWidth,
          innerWidth: window.innerWidth,
          innerHeight: window.innerHeight,
        };
      })()`);
      assert(layout.lang === "fa" && layout.dir === "rtl", `document language ${layout.lang}/${layout.dir}`);
      assert(layout.hasForm && layout.width > 0, "the Schedule settings form is not rendered in Persian");
      assert(layout.innerWidth === 1280 && layout.innerHeight === 720, `viewport ${layout.innerWidth}x${layout.innerHeight}`);
      assert(layout.overflow === false, "the page has horizontal overflow at 1280");
      await capture(page, "07-schedule-fa-1280x720");
      return layout;
    });

    await scenario("09", "The walk left no uncaught exception, console error or 5xx", async () => {
      assert(exceptions.length === 0, `page exceptions: ${exceptions.slice(0, 3).join(" | ")}`);
      assert(consoleErrors.length === 0, `console errors: ${consoleErrors.slice(0, 3).join(" | ")}`);
      assert(apiFailures.length === 0, `API 5xx: ${JSON.stringify(apiFailures.slice(0, 3))}`);
      return { exceptions: exceptions.length, consoleErrors: consoleErrors.length, apiFailures: apiFailures.length, writes: writes.length };
    });

    report.finishedAt = new Date().toISOString();
    writeReport();
    log(`\nScenarios: ${scenarios.filter((item) => item.status === "pass").length} passed, ${scenarios.filter((item) => item.status === "fail").length} failed`);
  } catch (error) {
    log(`FAILED: ${error instanceof Error ? error.stack ?? error.message : String(error)}`);
    try {
      await capture(page, "99-failure");
    } catch (captureError) {
      log(`screenshot after failure failed: ${captureError}`);
    }
    report.finishedAt = new Date().toISOString();
    writeReport();
  } finally {
    try { page.cdp.close(); } catch {}
    await chrome.stop().catch(() => {});
    if (witness) await witness.stop();
  }

  const failed = scenarios.filter((entry) => entry.status !== "pass").length;
  if (failed > 0 || scenarios.length === 0) process.exitCode = 1;
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exit(1);
});
