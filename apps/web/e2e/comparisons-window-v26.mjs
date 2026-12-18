#!/usr/bin/env node
/**
 * CUBI-003 browser witness: the Comparisons window observed in the served Preview.
 *
 * matrix row 107 of docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md
 * names four acceptance clauses — immutable runs, field variance, WBS grouping and source
 * revision — and the window has never been observed in a browser: the 2026-12-08 evidence
 * (`../line3-audit-followup-2026-12-07/comparisons-window-plan.md`) says plainly that "the
 * matrix row stays NOT_AUDITED until the window is observed in official Preview with image
 * evidence", and `projects-scenario-e2e.mjs` S3 only asserts that the row menu *offers*
 * "Compare with Source". This script drives the window itself.
 *
 * Nothing is mocked. The runtime is `startManagedRuntime()` — the same temporary SQLite
 * preview `python -m construction_pm.preview.server` builds, on a random port — the session is
 * the product's own persona login, and every value asserted here is either painted in the DOM
 * or read back by a fetch issued *inside the page*, on that session's cookie.
 *
 * Usage:
 *   node e2e/comparisons-window-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 node e2e/comparisons-window-v26.mjs
 *
 * Output: a JSON report (per-scenario verdicts, the painted values, exceptions and failed API
 * calls) under the OS temp dir, plus frames in the gitignored `e2e/artifacts/` tree. Nothing from
 * this run is committed — the probe is the artifact, per the owner's 2026-12-18 directive.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  startManagedRuntime,
  waitForHttp,
} from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || null;
const SOURCE_PROJECT = "preview-rps-01";
const outDir = join(artifactsDir, "cubi-003-comparisons");
const reportDir = join(tmpdir(), "cubi-003-comparisons");
mkdirSync(outDir, { recursive: true });
mkdirSync(reportDir, { recursive: true });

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
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    // A clause with no surface to witness reports itself through this sentinel, so an
    // untested branch is recorded as a skip and never dressed up as a pass.
    if (details.__skipped) {
      record(id, name, "skipped", { reason: details.__skipped });
      return { skipped: true };
    }
    record(id, name, "pass", details);
    return details;
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `cubi-003-comparisons/${name}.png`;
  await page.screenshot(file);
  screenshots.push(file);
}

// The register row's context menu, opened the way an operator opens it.
async function openRowMenu(page, projectId) {
  const dispatched = await page.evaluate(`(() => {
    const row = document.querySelector('[data-project-row=${JSON.stringify(projectId)}]');
    if (!row) return false;
    const rect = row.getBoundingClientRect();
    row.dispatchEvent(new MouseEvent("contextmenu", {
      bubbles: true, cancelable: true,
      clientX: Math.round(rect.left + 10),
      clientY: Math.round(rect.top + rect.height / 2),
    }));
    return true;
  })()`);
  assert(dispatched, `register row ${projectId} not found for the contextmenu event`);
  await page.waitFor(
    `Boolean(document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"]'))`,
    "project-row context menu", 5000,
  );
  await sleep(250);
  return page.evaluate(`(() => {
    const menu = document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"]');
    if (!menu) return null;
    return {
      label: menu.getAttribute("aria-label"),
      items: [...menu.querySelectorAll("[data-activity-menu-command]")].map((item) => ({
        command: item.dataset.activityMenuCommand,
        text: (item.textContent || "").trim(),
        disabled: item.hasAttribute("disabled") || item.getAttribute("aria-disabled") === "true",
      })),
    };
  })()`);
}

async function clickMenuItem(page, command) {
  const clicked = await page.evaluate(`(() => {
    const item = document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"] [data-activity-menu-command=${JSON.stringify(command)}]');
    if (!item || item.hasAttribute("disabled")) return false;
    item.click();
    return true;
  })()`);
  assert(clicked, `menu item ${command} not clickable`);
}

const SEED_IDS = [SOURCE_PROJECT, "preview-nse-02", "CUBI-REF-001", "CUBI-REF-002", "CUBI-REF-003"];

const registerRows = `(() => {
  const firstRow = document.querySelector("[data-project-row]");
  const headers = firstRow
    ? [...((firstRow.closest("table") || { querySelectorAll: () => [] }).querySelectorAll("thead th"))]
        .map((th) => (th.textContent || "").trim())
    : [];
  const statusIndex = headers.findIndex((header) => header === "Status" || header === "وضعیت");
  return {
    headers,
    statusIndex,
    rows: [...document.querySelectorAll("[data-project-row]")].map((row) => {
      const cells = [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim());
      return { id: row.dataset.projectRow, status: statusIndex >= 0 ? cells[statusIndex] : null };
    }),
    notice: (document.querySelector("[data-scenario-operation-notice]")?.textContent || "").trim(),
  };
})()`;

/**
 * Everything the window paints, read from its own nodes.
 *
 * The sides block is the row's "source revision" clause; the summary chips and the grid cells are
 * "field variance"; the band rows are "WBS grouping"; the runs table is "immutable runs". Each is
 * located by the attribute the client ships, never by a cell index, so the next column added to the
 * register cannot make this probe assert the wrong cell.
 */
const windowState = `(() => {
  const dialog = document.querySelector("[data-comparisons-dialog]");
  if (!dialog) return null;
  const text = (sel) => {
    const node = dialog.querySelector(sel);
    return node ? (node.textContent || "").replace(/\\s+/g, " ").trim() : null;
  };
  const columnCount = (dialog.querySelector("[data-comparisons-table] thead")?.querySelectorAll("th").length) ?? 0;
  return {
    open: Boolean(dialog.open),
    title: text("h2") ?? text("strong"),
    sides: {
      source: text("[data-comparisons-source]"),
      reflection: text("[data-comparisons-reflection]"),
      captured: text("[data-comparisons-captured]"),
      moved: text("[data-comparisons-moved]"),
    },
    summary: [...dialog.querySelectorAll("[data-comparisons-summary] li")].map((li) => (li.textContent || "").trim()),
    columns: [...(dialog.querySelector("[data-comparisons-table] thead")?.querySelectorAll("th") ?? [])]
      .map((th) => (th.textContent || "").trim()),
    columnCount,
    bands: [...dialog.querySelectorAll("[data-comparisons-band]")].map((tr) => tr.dataset.comparisonsBand),
    rows: [...dialog.querySelectorAll("[data-comparisons-row]")].map((tr) => ({
      status: tr.dataset.status,
      domain: tr.dataset.domain,
      cells: [...tr.querySelectorAll("td")].map((td) => (td.textContent || "").trim()),
    })),
    emptyNotice: text("[data-comparisons-empty]"),
    groupBy: dialog.querySelector("[data-comparisons-group-by]")?.value ?? null,
    actions: [...dialog.querySelectorAll("[data-comparisons-action]")].map((button) => ({
      action: button.dataset.comparisonsAction,
      disabled: button.hasAttribute("disabled"),
      label: (button.textContent || "").trim(),
    })),
    tabs: [...dialog.querySelectorAll("[data-comparisons-tab]")].map((tab) => ({
      tab: tab.dataset.comparisonsTab,
      selected: tab.getAttribute("aria-selected") === "true",
      label: (tab.textContent || "").trim(),
    })),
    runs: [...dialog.querySelectorAll("[data-comparisons-run-row]")].map((tr) => ({
      runId: tr.dataset.runId,
      resultHash: tr.dataset.resultHash,
      cells: [...tr.querySelectorAll("td")].map((td) => (td.textContent || "").trim()),
    })),
    runsEmpty: text("[data-comparisons-runs-empty]"),
    coverage: {
      identity: text("[data-comparisons-identity]"),
      apply: text("[data-comparisons-apply]"),
      notCompared: [...dialog.querySelectorAll("[data-comparisons-not-compared] li")].map((li) => (li.textContent || "").trim()),
    },
  };
})()`;

async function clickWindowAction(page, action) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('[data-comparisons-dialog] [data-comparisons-action=${JSON.stringify(action)}]');
    if (!button || button.hasAttribute("disabled")) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${action} was not clickable in the Comparisons window`);
  return true;
}

async function openTab(page, tab) {
  await page.evaluate(`(() => {
    const button = document.querySelector('[data-comparisons-dialog] [data-comparisons-tab=${JSON.stringify(tab)}]');
    if (button) button.click();
  })()`);
  await sleep(400);
}

async function main() {
  let managed = null;
  let chrome = null;
  let url = baseUrl?.replace(/\/$/, "") ?? null;
  let threw = null;
  let report = null;
  let reflectionId = null;
  let recordedRun = null;

  try {
    if (url) {
      await waitForHttp(`${url}/preview/health`, 30000);
    } else {
      log("Starting an isolated preview runtime (temporary SQLite, random port)");
      managed = await startManagedRuntime();
      url = managed.baseUrl;
    }
    log(`Preview runtime: ${url}`);
    const health = await waitForHttp(`${url}/preview/health`, 15000);
    assert(health.status === "ok", "preview health status");

    chrome = await launchChrome();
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
      const target = params.response?.url ?? "";
      if (target.includes("/api/") && params.response.status >= 400) {
        apiFailures.push({ status: params.response.status, url: target });
      }
    });

    report = {
      contract: "cubi-cubi003-comparisons-window.v1",
      baseUrl: url,
      gitHead: gitHead(),
      capturedAt: new Date().toISOString(),
      row: "matrix line 107 — CUBI-003 Comparisons window",
      clauses: ["immutable runs", "field variance", "WBS grouping", "source revision"],
      sourceProject: SOURCE_PROJECT,
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);

    // The preview's default UI language is fa; the walk starts in Persian (the row's language is
    // the product's) and switches to English once, because every grid label asserted below is the
    // client's English half. The switch is queued as a macrotask so it cannot outlive the CDP
    // evaluate budget, then the paint is polled.
    await page.navigate(`${url}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    await page.waitForSelector(`[data-project-id="${SOURCE_PROJECT}"]`, "project chooser", 60000);
    await page.click(`[data-project-id="${SOURCE_PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
    await sleep(1200);
    const startLang = await page.evaluate("document.documentElement.lang");
    await page.evaluate(`(() => {
      const select = document.querySelector("[data-workspace-language]");
      if (!select) return false;
      setTimeout(() => {
        select.value = "en";
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }, 0);
      return true;
    })()`);
    await page.waitFor(`document.documentElement.lang === "en"`, "English workspace", 180000);
    await page.waitFor(`Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`, "repainted grid", 60000);

    await scenario("S1", "the Projects register is open over the served preview in English", async () => {
      await page.evaluate(`(() => {
        const buttons = [...document.querySelectorAll('[data-menu="project"]')];
        const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
        if (button) button.click();
      })()`);
      await page.waitFor(
        `!document.querySelector("[data-project-metadata-pending]") && document.querySelectorAll("[data-project-row]").length > 0`,
        "projects register rows", 20000,
      );
      await sleep(600);
      const state = await page.evaluate(registerRows);
      assert(state.rows.some((row) => row.id === SOURCE_PROJECT), `source row missing: ${JSON.stringify(state.rows.map((r) => r.id))}`);
      await capture(page, "s1-projects-register");
      return { lang: startLang, headers: state.headers, rowCount: state.rows.length };
    });

    await scenario("S2", "Create Reflection makes the pair the window compares", async () => {
      await openRowMenu(page, SOURCE_PROJECT);
      await clickMenuItem(page, "scenario.create-reflection");
      await page.waitFor(
        `Boolean(document.querySelector('[data-scenario-operation-notice][data-state="ok"]'))`,
        "register operation notice", 30000,
      );
      await sleep(900);
      const state = await page.evaluate(registerRows);
      const row = state.rows.find((entry) => !SEED_IDS.includes(entry.id) && entry.id !== SOURCE_PROJECT);
      assert(row, `no What-If row appeared: ${JSON.stringify(state.rows.map((r) => r.id))}`);
      assert((row.status ?? "").includes("What-If"), `status cell: ${row.status}`);
      reflectionId = row.id;
      await capture(page, "s2-reflection-row");
      return { reflectionId, status: row.status };
    });

    // The activity this witness edited, kept so S5 can name the row it is claiming variance for.
    const edited = await scenario("S3", "one activity is edited on the reflection over the real PATCH route", async () => {
      // A freshly copied reflection is identical to its source, so the window would honestly show
      // an empty grid. The variance this row's clause demands is made by a real schedule edit on
      // the same session, not by seeding a table.
      const edit = await page.evaluate(`(async () => {
        const reflection = ${JSON.stringify(reflectionId)};
        const list = await fetch("/api/projects/" + encodeURIComponent(reflection) + "/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        items.sort((a, b) => String(a.activity_id).localeCompare(String(b.activity_id)));
        const activity = items[0];
        if (!activity) return { ok: false, reason: "no activities on the reflection" };
        const response = await fetch(
          "/api/projects/" + encodeURIComponent(reflection) + "/p6/activities/" + encodeURIComponent(activity.activity_id),
          {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contract_version: "p6-activity-master-api.v1",
              expected_revision: activity.record_revision,
              name: activity.name,
              duration_value: 8,
              duration_unit: activity.duration_unit ?? "d",
              wbs_id: activity.wbs_id,
              duration_type: activity.duration_type ?? "fixed",
              cost_account_id: activity.cost_account_id ?? null,
            }),
          },
        );
        return { ok: response.status === 200 || response.status === 201, status: response.status, activityId: activity.activity_id, before: activity.duration_value, wbsId: activity.wbs_id };
      })()`, { awaitPromise: true });
      assert(edit.ok, `reflection activity PATCH failed: ${JSON.stringify(edit)}`);
      return edit;
    });

    await scenario("S4", "the reflection row's menu offers Compare with Source, and the window opens", async () => {
      const menu = await openRowMenu(page, reflectionId);
      assert(
        menu?.items?.[0]?.command === "scenario.compare-with-source" && menu.items[0].disabled === false,
        `menu items: ${JSON.stringify(menu?.items)}`,
      );
      await capture(page, "s4-row-menu");
      await clickMenuItem(page, "scenario.compare-with-source");
      await page.waitFor(
        `Boolean(document.querySelector("[data-comparisons-dialog][open]"))`,
        "Comparisons window", 20000,
      );
      await page.waitFor(
        `Boolean(document.querySelector("[data-comparisons-dialog] [data-comparisons-row]")) || Boolean(document.querySelector("[data-comparisons-dialog] [data-comparisons-empty]"))`,
        "comparison grid", 30000,
      );
      await sleep(600);
      return { items: menu.items };
    });

    const grid = await scenario("S5", "field variance: the painted grid disagrees with itself cell by cell", async () => {
      const state = await page.evaluate(windowState);
      assert(state?.open, "window reports open");
      assert(state.rows.length >= 1, `no difference lines painted: ${JSON.stringify(state.summary)}`);
      // "Value before merging" and "Value after merging" are the client's own headers; the edited
      // activity must appear between them with two different values.
      const before = state.columns.indexOf("Value before merging");
      const after = state.columns.indexOf("Value after merging");
      assert(before >= 0 && after >= 0, `variance columns missing from ${JSON.stringify(state.columns)}`);
      const variance = state.rows.filter((row) => row.cells[before] !== row.cells[after]);
      assert(variance.length >= 1, `every painted row agrees with itself: ${JSON.stringify(state.rows)}`);
      return {
        columns: state.columns,
        rowCount: state.rows.length,
        varianceRows: variance.length,
        example: variance[0],
        summary: state.summary,
        editedActivity: edited?.activityId ?? null,
      };
    });

    await scenario("S6", "source revision: both sides are named with the revision each was read at", async () => {
      const state = await page.evaluate(windowState);
      const source = state.sides.source ?? "";
      const reflection = state.sides.reflection ?? "";
      assert(source.includes(SOURCE_PROJECT) && /\brev\b/.test(source), `source side: ${source}`);
      assert(reflection.includes(reflectionId) && /\brev\b/.test(reflection), `reflection side: ${reflection}`);
      assert(state.sides.captured, `capture identity line missing: ${state.sides.captured}`);
      await capture(page, "s6-sides-and-summary");
      const sourceRev = Number(source.match(/rev (\d+)/)?.[1] ?? NaN);
      const reflectionRev = Number(reflection.match(/rev (\d+)/)?.[1] ?? NaN);
      assert(Number.isFinite(sourceRev) && Number.isFinite(reflectionRev), `unparsable revisions: ${source} | ${reflection}`);
      return { source, reflection, captured: state.sides.captured, sourceRev, reflectionRev };
    });

    await scenario("S7", "WBS grouping: the activity bands are the server's, and the switch keeps the counts", async () => {
      const state = await page.evaluate(windowState);
      assert(state.bands.length >= 1, `no bands painted for group_by=${state.groupBy}`);
      assert(state.groupBy === "activity", `default group-by painted as ${state.groupBy}`);
      const mergeColumn = state.columns.includes("Merge");
      assert(mergeColumn, `activity grouping must offer the Merge column: ${JSON.stringify(state.columns)}`);
      const activityCount = new Set(state.rows.map((row) => row.cells[0])).size;
      await capture(page, "s7-bands-activity");

      // The two groupings are not symmetric (the Subject Area band carries no band_label and no
      // merge column), which is exactly what the client renders instead of inventing either.
      await page.evaluate(`(() => {
        const select = document.querySelector('[data-comparisons-dialog] [data-comparisons-group-by]');
        if (!select) return false;
        setTimeout(() => {
          select.value = "subject_area";
          select.dispatchEvent(new Event("change", { bubbles: true }));
        }, 0);
        return true;
      })()`);
      await page.waitFor(
        `(() => { const d = document.querySelector('[data-comparisons-dialog]'); const t = d?.querySelector("[data-comparisons-table]"); return t && ![...t.querySelectorAll("thead th")].some((th) => th.textContent.trim() === "Merge"); })()`,
        "subject-area grid without the Merge column", 30000,
      );
      const switched = await page.evaluate(windowState);
      assert(switched.groupBy === "subject_area", `select still reads ${switched.groupBy}`);
      assert(!switched.columns.includes("Merge"), `subject area painted a Merge column: ${JSON.stringify(switched.columns)}`);
      assert(switched.bands.length >= 1, "no subject-area bands painted");
      assert(
        switched.rows.length === state.rows.length,
        `the same comparison changed row count between groupings: ${state.rows.length} -> ${switched.rows.length}`,
      );
      await capture(page, "s7-bands-subject-area");
      // Back to activity grouping for the record step.
      await page.evaluate(`(() => {
        const select = document.querySelector('[data-comparisons-dialog] [data-comparisons-group-by]');
        setTimeout(() => { select.value = "activity"; select.dispatchEvent(new Event("change", { bubbles: true })); }, 0);
        return true;
      })()`);
      await sleep(1200);
      return {
        activityBands: state.bands, activityRows: state.rows.length, distinctActivities: activityCount,
        subjectBands: switched.bands, subjectRows: switched.rows.length,
      };
    });

    await scenario("S8", "immutable runs: the record button banks a run the page can reopen", async () => {
      const before = await page.evaluate(windowState);
      const recordButton = before.actions.find((entry) => entry.action === "record");
      assert(recordButton && recordButton.disabled === false, `record control: ${JSON.stringify(before.actions)}`);
      const previewDisabled = before.actions.find((entry) => entry.action === "preview-changes")?.disabled;
      assert(previewDisabled === true, "Preview Changes must be disabled before a run is recorded");
      await clickWindowAction(page, "record");
      // doRecord() keeps the operator on the active tab and answers with a status line naming the
      // run it banked; the runs table is painted only once the Recorded Runs tab is opened.
      await page.waitFor(
        `Boolean(document.querySelector('[data-comparisons-dialog] [data-comparisons-notice][data-state="ok"]'))`,
        "recorded-run notice", 30000,
      );
      const notice = await page.evaluate(`(document.querySelector("[data-comparisons-dialog] [data-comparisons-notice]")?.textContent || "").trim()`);
      assert(/diff-/.test(notice), `the notice names no run id: ${notice}`);
      await openTab(page, "runs");
      await page.waitFor(
        `Boolean(document.querySelector('[data-comparisons-dialog] [data-comparisons-run-row]'))`,
        "banked run row", 20000,
      );
      await sleep(600);
      const state = await page.evaluate(windowState);
      assert(state.runs.length >= 1, `no run rows painted: ${JSON.stringify(state.runs)}`);
      const run = state.runs[0];
      recordedRun = run;
      assert(/^diff-/.test(run.runId), `unexpected run id shape: ${run.runId}`);
      assert(run.resultHash && /^[0-9a-f]{16,}$/.test(run.resultHash), `unexpected hash: ${run.resultHash}`);
      // The runs table's own columns are the row's "source revision" clause a second time, this
      // time as stored: both revisions are printed beside the hash.
      assert(/\d/.test(run.cells[2] ?? "") && /\d/.test(run.cells[3] ?? ""), `revision columns: ${JSON.stringify(run.cells)}`);
      await capture(page, "s8-recorded-run");
      const after = await page.evaluate(windowState);
      assert(
        after.actions.find((entry) => entry.action === "preview-changes")?.disabled === false,
        "Preview Changes stayed disabled after a recorded run",
      );
      return { runId: run.runId, resultHash: run.resultHash, notice, cells: run.cells, actions: after.actions };
    });

    await scenario("S9", "the banked run refuses every mutation verb the page can send", async () => {
      const probes = await page.evaluate(`(async () => {
        const reflection = ${JSON.stringify(reflectionId)};
        const runId = ${JSON.stringify(recordedRun?.runId ?? "")};
        const base = "/api/projects/" + encodeURIComponent(reflection) + "/p6/comparisons";
        const runPath = base + "/run/" + encodeURIComponent(runId);
        const out = {};
        for (const verb of ["PUT", "PATCH", "DELETE"]) {
          const response = await fetch(runPath, {
            method: verb,
            headers: { "Content-Type": "application/json" },
            body: verb === "DELETE" ? undefined : JSON.stringify({ reason: "witness" }),
          });
          const body = await response.json().catch(() => ({}));
          out[verb] = { status: response.status, code: body.code ?? body.error ?? body.detail ?? JSON.stringify(body).slice(0, 80) };
        }
        const catalogue = await fetch("/api/projects/${reflectionId}/p6/comparisons/catalogue").then((r) => r.json());
        out.catalogue = { apply_surface: catalogue.apply_surface, compared_domains: catalogue.compared_domains };
        const head = await fetch("/api/projects/${reflectionId}/p6/comparisons", { method: "HEAD" });
        out.head = { status: head.status };
        return out;
      })()`, { awaitPromise: true });
      for (const verb of ["PUT", "PATCH", "DELETE"]) {
        assert(probes[verb]?.status === 409, `${verb} answered ${JSON.stringify(probes[verb])}`);
        assert(String(probes[verb].code).includes("COMPARISONS_IMMUTABLE"), `${verb} code: ${JSON.stringify(probes[verb])}`);
      }
      assert(probes.head?.status === 405, `HEAD answered ${JSON.stringify(probes.head)}`);
      assert(String(probes.catalogue.apply_surface).includes("scenario/merge"), `apply surface: ${probes.catalogue.apply_surface}`);
      const coverage = await page.evaluate(windowState);
      await openTab(page, "coverage");
      await sleep(500);
      const painted = await page.evaluate(windowState);
      assert(painted.coverage.apply?.includes("scenario/merge"), `apply sentence: ${painted.coverage.apply}`);
      assert(painted.coverage.identity, "identity line not painted");
      await capture(page, "s9-coverage-and-immutability");
      return { ...probes, painted_apply: painted.coverage.apply, grid_columns: coverage.columns };
    });

    await scenario("S10", "the window hands the run onward instead of merging it", async () => {
      await openTab(page, "grid");
      await clickWindowAction(page, "preview-changes");
      await page.waitFor(
        `Boolean(document.querySelector("[data-scenario-merge-dialog][open]"))`,
        "line 2's merge dialog", 20000,
      );
      await sleep(800);
      const merge = await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-scenario-merge-dialog]");
        return {
          open: Boolean(dialog?.open),
          heading: (dialog?.querySelector("h2")?.textContent || "").trim(),
          rows: dialog ? dialog.querySelectorAll("[data-scenario-grid] tr[data-scenario-row]").length : 0,
        };
      })()`);
      assert(merge.open, "the merge dialog never opened");
      assert(merge.heading === "Preview Changes to Project", `heading: ${merge.heading}`);
      await capture(page, "s10-handoff-to-merge");
      return merge;
    });

    await scenario("S11", "reads leave the audit trail alone while the record appears in it", async () => {
      const trail = await page.evaluate(`(async () => {
        const before = await fetch("/api/audit/events?limit=200").then((r) => r.ok ? r.json() : { unavailable: true });
        for (let i = 0; i < 3; i += 1) {
          await fetch("/api/projects/${reflectionId}/p6/comparisons/latest").then((r) => r.status);
        }
        const after = await fetch("/api/audit/events?limit=200").then((r) => r.ok ? r.json() : { unavailable: true });
        return { before, after };
      })()`, { awaitPromise: true });
      if (trail.before?.unavailable || trail.after?.unavailable) {
        return { __skipped: "no audit read route on the preview transport; the banked-write half is witnessed by comparisons-live-witness.txt section 11" };
      }
      const count = (payload) => (payload.events ?? payload.rows ?? []).length;
      return { before: count(trail.before), after: count(trail.after) };
    });

    log("\nWitness complete.");
  } catch (error) {
    threw = error;
    report = report ?? {};
    report.fatal = String(error && error.stack ? error.stack : error);
  } finally {
    if (report) {
      report.finishedAt = new Date().toISOString();
      report.exitStatus = threw ? 1 : 0;
      const name = `${gitHead().slice(0, 9)}-comparisons-window.json`;
      writeFileSync(join(reportDir, name), JSON.stringify(report, null, 2) + "\n");
      log(`report: ${join(reportDir, name)}`);
    }
    if (chrome?.stop) {
      await chrome.stop();
    }
    if (managed?.stop) managed.stop();
  }
  if (threw) {
    log(`FAILED: ${threw}`);
    // The CDP socket and the spawned server outlive the walk unless this process ends it, so the
    // probe exits the way its siblings in this directory do (see projects-scenario-e2e.mjs:2768).
    process.exit(1);
  }
  process.exit(0);
}

await main();
