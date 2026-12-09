#!/usr/bin/env node
/**
 * Browser E2E for the Projects register's scenario journey (DEC-011 mount).
 *
 * It drives the real local full-stack preview: right-clicking a normal project
 * row must offer Create Reflection, the server must copy the source through its
 * 201 route, the register must re-read the session list and show the new
 * What-If row, right-clicking that row must offer Preview Changes to Project,
 * and the merge dialog must present the server's preview grid with the honest
 * disabled controls (.xer backup, Delete/Replace). Nothing is mocked.
 *
 * S4b drives the dialog's own controls through the real page — Select All / Clear
 * All, the per-activity Merge checkbox, the group-by switch and the Display menu —
 * so DEC-011's page-mounting half is witnessed rather than claimed, and S5 applies
 * from the state S4b leaves behind.
 *
 * S8 closes the other open half of DEC-011 in the page: a fresh reflection, the
 * Prior-to-merging baseline box ticked (it arrives unticked, Help p.22), Merge
 * Changes, and then the source project's own /p6/baselines read must show the
 * baseline the box promised — next -B name, USER_SELECTED, notes naming the
 * reflection it guards. The service half is pinned in tests/test_scenario_merge.py;
 * this is the transport and the read model agreeing with it.
 *
 * S7 needs a row the register classifies as Shared, and the preview seeds no such
 * build (its reference bundle projects stay personal), so the probe stages one
 * into its own temporary database through e2e/stage-shared-reference.py — the
 * product's PreviewStore plus SQLiteReferenceJournal — and then witnesses the
 * badged row, the disabled menu item, and the service's 403 refusal (SC-05,
 * DEC-013).
 *
 * Usage:
 *   node e2e/projects-scenario-e2e.mjs            # starts its own runtime
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 node e2e/projects-scenario-e2e.mjs
 */

import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, startManagedRuntime } from "./preview-e2e.mjs";

const here = dirname(fileURLToPath(import.meta.url));

const baseUrl = process.env.CUBI_PREVIEW_URL || null;
const outDir = join(artifactsDir, "projects-scenario");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", "scenario-register-mount-2026-12-08");
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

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
    // A body that had no surface to witness reports it through this sentinel, so an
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

const registerState = `(() => {
  const rows = [...document.querySelectorAll("[data-project-row]")].map((row) => ({
    id: row.dataset.projectRow,
    current: row.getAttribute("aria-current") === "true",
    cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim()),
    sharedBadge: Boolean(row.querySelector(".cp-project-shared-badge")),
  }));
  const notice = document.querySelector("[data-scenario-operation-notice]");
  return {
    rows,
    notice: notice ? { state: notice.dataset.state, text: (notice.textContent || "").trim() } : null,
  };
})()`;

const menuState = `(() => {
  const menu = document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"]');
  if (!menu) return null;
  return {
    label: menu.getAttribute("aria-label"),
    items: [...menu.querySelectorAll("[data-activity-menu-command]")].map((item) => ({
      command: item.dataset.activityMenuCommand,
      text: (item.textContent || "").trim(),
      disabled: item.hasAttribute("disabled") || item.getAttribute("aria-disabled") === "true",
      reason: item.getAttribute("title") ?? null,
    })),
  };
})()`;

async function capture(page, name) {
  const file = `projects-scenario/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function openRowMenu(page, projectId) {
  const dispatched = await page.evaluate(`(() => {
    const row = document.querySelector('[data-project-row=${JSON.stringify(projectId)}]');
    if (!row) return false;
    const rect = row.getBoundingClientRect();
    row.dispatchEvent(new MouseEvent("contextmenu", {
      bubbles: true,
      cancelable: true,
      clientX: Math.round(rect.left + 10),
      clientY: Math.round(rect.top + rect.height / 2),
    }));
    return true;
  })()`);
  assert(dispatched, `register row ${projectId} not found for the contextmenu event`);
  await page.waitFor(
    `Boolean(document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"]'))`,
    "project-row context menu",
    5000,
  );
  await sleep(250);
  return page.evaluate(menuState);
}

async function closeMenu(page) {
  await page.evaluate(`(() => {
    document.body.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
    const menu = document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"]');
    if (menu) menu.remove();
    return true;
  })()`);
  await sleep(150);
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

const SHARED_PROJECT = "CUBI-DAM-001";
const SHARED_READ_ONLY_REASON = "Shared reference projects are read-only and cannot be reflected.";

// Same rule the managed runtime uses to pick the interpreter, so the staging step
// runs under the Python that the repository's own probes already trust.
function pythonCommand() {
  const configured = process.env.CUBI_PYTHON?.trim();
  if (configured) return { executable: configured, prefix: [] };
  if (process.platform === "win32") return { executable: "py", prefix: ["-3"] };
  return { executable: "python3", prefix: [] };
}

/**
 * Give the source project the one cost row the baseline capture needs to detect a currency
 * (e2e/stage-cost-currency.py, the product's SQLiteP6ResourceAssignmentRepository). Idempotent.
 */
function stageCostCurrency(database) {
  const command = pythonCommand();
  const run = spawnSync(
    command.executable,
    [...command.prefix, join(here, "stage-cost-currency.py"), "--database", database],
    { encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } },
  );
  const stdout = (run.stdout ?? "").trim();
  const stderr = (run.stderr ?? "").trim();
  assert(run.status === 0, `staging the cost row failed: ${stderr || stdout}`);
  return JSON.parse(stdout.split(/\r?\n/).filter(Boolean).pop());
}

/**
 * Stage the shared reference build in the runtime's own temporary database through
 * the product's store and SQLite reference journal (e2e/stage-shared-reference.py).
 * Idempotent, so a re-run of this probe never fails on an existing registry row.
 */
function stageSharedReference(database) {
  const command = pythonCommand();
  const run = spawnSync(
    command.executable,
    [...command.prefix, join(here, "stage-shared-reference.py"), "--database", database],
    { encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } },
  );
  const stdout = (run.stdout ?? "").trim();
  const stderr = (run.stderr ?? "").trim();
  assert(
    run.status === 0,
    `shared reference staging failed (exit ${run.status}): ${stdout || stderr || command.executable} ${JSON.stringify([...command.prefix, "e2e/stage-shared-reference.py"])}`,
  );
  return stdout;
}

/**
 * Select a project, force the English workspace, and open the Projects register.
 * Used by the first load and again by S7 after staging, so both witness the same
 * navigation path rather than a probe-only shortcut.
 */
async function openRegister(page, projectId = "preview-rps-01") {
  await page.waitForSelector(`[data-project-id="${projectId}"]`, "project selection");
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1200);
  await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = "en";
    if (select.value !== "en") return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  await sleep(1200);
  await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="project"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  await page.waitFor(
    `!document.querySelector("[data-project-metadata-pending]") && document.querySelectorAll("[data-project-row]").length > 0`,
    "projects register rows",
    15000,
  );
  await sleep(600);
  return page.evaluate(registerState);
}

const dialogState = `(() => {
  const dialog = document.querySelector("[data-scenario-merge-dialog]");
  if (!dialog) return null;
  const form = dialog.querySelector("[data-scenario-form]");
  const radios = (name) => [...form.querySelectorAll('input[name="' + name + '"]')].map((input) => ({
    value: input.value,
    checked: input.checked,
    disabled: input.disabled,
  }));
  return {
    open: dialog.open,
    heading: dialog.querySelector("h2")?.textContent?.trim() ?? null,
    parties: (dialog.querySelector(".cp-scenario-parties")?.textContent || "").replace(/\\s+/g, " ").trim(),
    readonly: dialog.querySelector("[data-scenario-readonly]")?.textContent?.trim() ?? null,
    groupBy: radios("group-by"),
    gridRows: [...dialog.querySelectorAll("[data-scenario-grid] tr")].map((row) =>
      [...row.querySelectorAll("th,td")].map((cell) => (cell.textContent || "").trim())),
    // S4b reads the grid's grouping and the Merge column itself: which activity each
    // group is keyed by, and which marks exist, are checked and are disabled.
    gridKeys: [...dialog.querySelectorAll("[data-scenario-grid] tr")].map((row) => row.dataset.scenarioRow ?? null),
    marks: [...form.querySelectorAll("[data-scenario-mark]")].map((input) => ({
      activityId: input.dataset.scenarioMark ?? null,
      checked: input.checked,
      disabled: input.disabled,
    })),
    actions: {
      selectAll: {
        disabled: form.querySelector('[data-scenario-action="select-all"]')?.disabled ?? null,
        text: form.querySelector('[data-scenario-action="select-all"]')?.textContent?.trim() ?? null,
      },
      clearAll: {
        disabled: form.querySelector('[data-scenario-action="clear-all"]')?.disabled ?? null,
        text: form.querySelector('[data-scenario-action="clear-all"]')?.textContent?.trim() ?? null,
      },
    },
    display: {
      label: (dialog.querySelector(".cp-scenario-display span")?.textContent || "").trim(),
      aria: dialog.querySelector("[data-scenario-display]")?.getAttribute("aria-label") ?? null,
      value: dialog.querySelector("[data-scenario-display]")?.value ?? null,
      options: [...(dialog.querySelectorAll("[data-scenario-display] option") ?? [])].map((option) => option.textContent.trim()),
    },
    gridEmpty: Boolean(dialog.querySelector(".cp-scenario-grid-empty")),
    xer: {
      disabled: Boolean(form.querySelector(".cp-scenario-prior-option.is-disabled input[disabled]")),
      reason: form.querySelector(".cp-scenario-prior-option.is-disabled")?.getAttribute("title") ?? null,
    },
    baseline: (() => {
      const box = form.querySelector("[data-scenario-baseline-copy]");
      const wrap = box ? box.closest("label") : null;
      return {
        checked: box ? box.checked : null,
        disabled: box ? Boolean(box.disabled) : null,
        label: ((wrap && wrap.querySelector("span") ? wrap.querySelector("span").textContent : "") || "").trim(),
        note: ((wrap && wrap.querySelector("small") ? wrap.querySelector("small").textContent : "") || "").trim(),
      };
    })(),
    afterMerging: radios("after-merging"),
    merge: {
      disabled: form.querySelector("[data-scenario-merge]")?.hasAttribute("disabled") ?? null,
      text: form.querySelector("[data-scenario-merge]")?.textContent?.trim() ?? null,
    },
    notice: (form.querySelector("[data-scenario-notice]")?.textContent || "").trim(),
  };
})()`;

async function main() {
  let managed = null;
  let url = baseUrl?.replace(/\/$/, "") ?? null;
  let threw = null;
  let report = null;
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
      const target = params.response?.url ?? "";
      if (target.includes("/api/") && params.response.status >= 400) {
        apiFailures.push({ status: params.response.status, url: target });
      }
    });

    report = {
      contract: "cubi-scenario-register-mount.v5",
      baseUrl: url,
      gitHead: gitHead(),
      capturedAt: new Date().toISOString(),
      // v2 adds S7's staged shared reference fixture: the project row and its
      // cubi_reference_project registry row are written into this runtime's own
      // temporary database through the product's store and SQLite journal.
      // v3 adds S4b, which drives the dialog's own controls — Select/Clear All, the
      // per-activity Merge mark, the group-by switch, the Display select and the
      // Merge-enabled invariant — through the real page, not only the unit tests.
      fixtures: {
        sharedReference: { script: "apps/web/e2e/stage-shared-reference.py", projectId: SHARED_PROJECT },
      },
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
    };

    const seededIds = ["preview-rps-01", "preview-nse-02", "CUBI-REF-001", "CUBI-REF-002", "CUBI-REF-003"];
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);

    await page.navigate(`${url}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    await openRegister(page);
    const before = await page.evaluate(registerState);
    assert(before.rows.some((row) => row.id === "preview-rps-01"), "source project row preview-rps-01 in the register");

    await scenario("S1", "a normal project row's context menu offers Create Reflection", async () => {
      const menu = await openRowMenu(page, "preview-rps-01");
      assert(menu?.label === "Project", `menu aria-label is Project, got ${menu?.label}`);
      assert(
        menu.items.length === 1
        && menu.items[0].command === "scenario.create-reflection"
        && menu.items[0].text === "Create Reflection"
        && menu.items[0].disabled === false,
        `unexpected menu items: ${JSON.stringify(menu.items)}`,
      );
      await capture(page, "s1-source-row-menu");
      await closeMenu(page);
      return { items: menu.items };
    });

    let reflectionId = null;
    await scenario("S2", "Create Reflection copies the source and the register shows the What-If row", async () => {
      await openRowMenu(page, "preview-rps-01");
      await clickMenuItem(page, "scenario.create-reflection");
      await page.waitFor(
        `Boolean(document.querySelector('[data-scenario-operation-notice][data-state="ok"]'))`,
        "register operation notice",
        20000,
      );
      await sleep(900);
      const after = await page.evaluate(registerState);
      assert(after.notice?.text.startsWith("Reflection created"), `notice text: ${after.notice?.text}`);
      const newRow = after.rows.find((row) => !seededIds.includes(row.id) && row.id !== "preview-rps-01");
      assert(newRow, `no new register row appeared; rows=${JSON.stringify(after.rows.map((row) => row.id))}`);
      const statusCell = newRow.cells[6] ?? "";
      assert(statusCell.includes("What-If"), `new row ${newRow.id} status cell: ${statusCell}`);
      assert(after.rows.length === before.rows.length + 1, `register grew by exactly one row: ${before.rows.length} -> ${after.rows.length}`);
      reflectionId = newRow.id;
      await capture(page, "s2-reflection-in-register");
      return { notice: after.notice, reflectionId, statusCell };
    });

    const edit = await scenario("S2b", "the reflection's activity is edited over the real PATCH route so it differs from the source", async () => {
      // A freshly copied reflection is identical to its source, so an honest
      // preview refuses with NOTHING_TO_MERGE (409). The journey's difference
      // is made by a real schedule edit through the same PATCH endpoint the
      // workspace's activity editor uses, on the same session.
      const edit = await page.evaluate(`(async () => {
        const list = await fetch("/api/projects/${JSON.stringify(reflectionId).slice(1, -1)}/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        items.sort((a, b) => String(a.activity_id).localeCompare(String(b.activity_id)));
        const activity = items[0];
        if (!activity) return { ok: false, reason: "no activities on the reflection" };
        const response = await fetch(
          "/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/p6/activities/" + encodeURIComponent(activity.activity_id),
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
        const body = await response.json().catch(() => ({}));
        return { ok: response.status === 200 || response.status === 201, status: response.status, body, id: activity.activity_id, before: activity.duration_value };
      })()`, { awaitPromise: true });
      assert(edit.ok, `reflection activity PATCH failed: ${JSON.stringify(edit)}`);
      return { activityId: edit.id, durationBefore: edit.before, durationAfter: 8 };
    });

    await scenario("S3", "the What-If row's context menu offers Preview Changes to Project", async () => {
      const menu = await openRowMenu(page, reflectionId);
      // A reflection row carries exactly the two scenario commands the mount knows:
      // Compare with Source (CUBI-003) and Preview Changes to Project. The source
      // row keeps only Create Reflection, which S1 asserts, so the two menus cannot
      // be swapped by accident.
      assert(
        menu.items.length === 2
        && menu.items.every((entry) => entry.disabled === false && entry.reason === null)
        && menu.items[0].command === "scenario.compare-with-source"
        && menu.items[0].text === "Compare with Source"
        && menu.items[1].command === "scenario.preview-changes"
        && menu.items[1].text === "Preview Changes to Project",
        `unexpected reflection menu items: ${JSON.stringify(menu.items)}`,
      );
      await capture(page, "s3-reflection-row-menu");
      return { items: menu.items };
    });

    const dialog = await scenario("S4", "Preview Changes opens the merge dialog over the server grid", async () => {
      await clickMenuItem(page, "scenario.preview-changes");
      await page.waitFor(
        `Boolean(document.querySelector("[data-scenario-merge-dialog][open]"))`,
        "merge dialog",
        20000,
      );
      await sleep(700);
      const state = await page.evaluate(dialogState);
      assert(state.open, "dialog reported open");
      assert(state.heading === "Preview Changes to Project", `heading: ${state.heading}`);
      assert(state.parties.includes(reflectionId) && state.parties.includes("preview-rps-01"), `parties: ${state.parties}`);
      const checkedGroup = state.groupBy.find((radio) => radio.checked);
      assert(checkedGroup?.value === "activity", `default group-by: ${checkedGroup?.value}`);
      assert(state.gridEmpty === false, "the grid must not show the empty state");
      assert(state.gridRows.length >= 1, `grid rendered ${state.gridRows.length} difference rows`);
      const differenceRow = state.gridRows[0];
      assert(differenceRow[1]?.length > 0, `difference row field cell: ${JSON.stringify(differenceRow)}`);
      assert(differenceRow[2] !== differenceRow[3], `before/after must differ: ${JSON.stringify(differenceRow)}`);
      assert(state.xer.disabled === true && state.xer.reason?.includes(".xer"), `xer backup disabled with reason: ${state.xer.reason}`);
      const deleteRadio = state.afterMerging.find((radio) => radio.value === "delete");
      const replaceRadio = state.afterMerging.find((radio) => radio.value === "replace");
      const keepRadio = state.afterMerging.find((radio) => radio.value === "keep");
      assert(deleteRadio?.disabled && replaceRadio?.disabled && keepRadio?.checked === true && !keepRadio?.disabled,
        `after-merging radios: ${JSON.stringify(state.afterMerging)}`);
      await capture(page, "s4-merge-dialog");
      return { merge: state.merge, gridRowCount: state.gridRows.length - 1, xer: state.xer };
    });

    await scenario("S4b", "the dialog's controls behave in the browser: Select/Clear All, the per-activity mark, the group-by switch", async () => {
      // The dialog's state machine is unit-tested; this is the same machine driven
      // through the real page, because the acceptance gate for this line is a
      // browser witness and not a test count (DEC-011's remaining half).
      const read = () => page.evaluate(dialogState);
      const clickAction = async (action) => {
        const clicked = await page.evaluate(`(() => {
          const button = document.querySelector('[data-scenario-merge-dialog] [data-scenario-action="${action}"]');
          if (!button || button.disabled) return false;
          button.click();
          return true;
        })()`);
        assert(clicked, `${action} was not clickable`);
        await sleep(400);
        return read();
      };
      const toggleMark = async (activityId) => {
        const toggled = await page.evaluate(`(() => {
          const input = document.querySelector('[data-scenario-merge-dialog] [data-scenario-mark=${JSON.stringify(activityId)}]');
          if (!input || input.disabled) return false;
          input.click();
          return true;
        })()`);
        assert(toggled, `mark for ${activityId} was not clickable`);
        await sleep(400);
        return read();
      };
      const setGroupBy = async (value) => {
        const switched = await page.evaluate(`(() => {
          const input = document.querySelector('[data-scenario-merge-dialog] input[name="group-by"][value="${value}"]');
          if (!input || input.disabled) return false;
          input.click();
          return true;
        })()`);
        assert(switched, `group-by ${value} was not selectable`);
        await sleep(400);
        return read();
      };

      const initial = await read();
      assert(initial.marks.length >= 1, `the grid carries no Merge checkboxes: ${JSON.stringify(initial.marks)}`);
      assert(initial.marks.every((mark) => mark.checked && !mark.disabled),
        `Help p.21 marks every mergeable activity by default: ${JSON.stringify(initial.marks)}`);
      assert(initial.merge.disabled === false, "Merge Changes must be enabled while activities are marked");
      assert(initial.actions.selectAll.disabled === false && initial.actions.clearAll.disabled === false,
        `Select/Clear All availability: ${JSON.stringify(initial.actions)}`);
      assert(initial.actions.selectAll.text === "Select All" && initial.actions.clearAll.text === "Clear All",
        `grid action labels: ${JSON.stringify(initial.actions)}`);
      // Help p.113 renders the pair as "Display: Reflection Differences": the span
      // carries the sentence's colon, the select's accessible name is the bare label.
      assert(initial.display.label === "Display:" && initial.display.aria === "Display"
        && initial.display.value === "Reflection Differences",
        `Display menu: ${JSON.stringify(initial.display)}`);
      assert(initial.display.options.length === 1 && initial.display.options[0] === "Reflection Differences",
        `Display options: ${JSON.stringify(initial.display.options)}`);

      const cleared = await clickAction("clear-all");
      assert(cleared.marks.every((mark) => !mark.checked), `Clear All left marks checked: ${JSON.stringify(cleared.marks)}`);
      assert(cleared.merge.disabled === true,
        "Merge Changes must go disabled while nothing is marked, mirroring the server's SCENARIO_SELECTION_EMPTY");

      const selected = await clickAction("select-all");
      assert(selected.marks.every((mark) => mark.checked), `Select All did not re-mark every activity: ${JSON.stringify(selected.marks)}`);
      assert(selected.merge.disabled === false, "Merge Changes must return once something is marked");

      const target = initial.marks[0].activityId;
      const unmarked = await toggleMark(target);
      assert(unmarked.marks.find((mark) => mark.activityId === target)?.checked === false,
        `the individual mark for ${target} stayed checked: ${JSON.stringify(unmarked.marks)}`);
      assert(unmarked.merge.disabled === (unmarked.marks.every((mark) => !mark.checked)),
        `Merge enabled/disabled must follow the mark set exactly: ${JSON.stringify(unmarked.marks)} / ${JSON.stringify(unmarked.merge)}`);
      const remarked = await toggleMark(target);
      assert(remarked.marks.every((mark) => mark.checked) && remarked.merge.disabled === false,
        `re-marking ${target} did not restore the default: ${JSON.stringify(remarked.marks)}`);

      const byActivity = await read();
      const bySubject = await setGroupBy("subject_area");
      assert(bySubject.groupBy.find((radio) => radio.value === "subject_area")?.checked === true,
        `the subject-area radio did not take: ${JSON.stringify(bySubject.groupBy)}`);
      assert(bySubject.gridKeys[0] && bySubject.gridKeys[0] !== byActivity.gridKeys[0],
        `grouping did not change the grid keys: ${JSON.stringify(byActivity.gridKeys)} -> ${JSON.stringify(bySubject.gridKeys)}`);
      // Regrouping is a presentation change: the draft is keyed by activity, so the
      // same marks must survive it.
      assert(JSON.stringify(bySubject.marks) === JSON.stringify(byActivity.marks),
        `the marks changed when the grouping changed: ${JSON.stringify(byActivity.marks)} -> ${JSON.stringify(bySubject.marks)}`);
      const backToActivity = await setGroupBy("activity");
      assert(JSON.stringify(backToActivity.gridKeys) === JSON.stringify(byActivity.gridKeys),
        `switching back did not restore the activity grouping: ${JSON.stringify(backToActivity.gridKeys)}`);
      assert(backToActivity.marks.every((mark) => mark.checked) && backToActivity.merge.disabled === false,
        "the dialog must end where S5 needs it: everything marked, Merge enabled");
      await capture(page, "s4b-dialog-controls");
      return {
        marks: initial.marks,
        afterClearAll: cleared.marks.map((mark) => mark.checked),
        afterToggle: unmarked.marks.map((mark) => mark.checked),
        mergeDisabledWhenEmpty: cleared.merge.disabled,
        gridKeys: { activity: byActivity.gridKeys, subjectArea: bySubject.gridKeys },
        display: initial.display,
      };
    });

    await scenario("S5", "Merge Changes applies the marked changes to the source project", async () => {
      assert(!dialog.merge.disabled, `Merge Changes unexpectedly disabled (canWrite=false): ${JSON.stringify(dialog.merge)}`);
      await page.evaluate(`(() => {
        document.querySelector("[data-scenario-merge-dialog] [data-scenario-merge]")?.click();
        return true;
      })()`);
      // scenario-merge-dialog.ts closes and unmounts the dialog on a successful
      // apply and leaves it open with the refusal code in [data-scenario-notice]
      // otherwise; wait for either real ending instead of a fixed sleep.
      const ending = await page.evaluate(`(async () => {
        const deadline = Date.now() + 20000;
        while (Date.now() < deadline) {
          const dialog = document.querySelector("[data-scenario-merge-dialog]");
          if (!dialog || !dialog.open) return { applied: true, notice: null };
          const notice = dialog.querySelector("[data-scenario-notice]")?.textContent?.trim() ?? "";
          // "Merging changes…" is the in-flight status, not an ending.
          if (notice && notice !== "Merging changes…") return { applied: false, notice };
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
        return { applied: null, notice: null };
      })()`, { awaitPromise: true });
      assert(ending.applied === true, `the merge dialog neither applied nor refused: ${JSON.stringify(ending)}`);
      // The apply must be real: the source project now carries the reflection's
      // edited duration, witnessed over the same API the workspace reads, and
      // the reflection's merge log records the apply.
      const witness = await page.evaluate(`(async () => {
        const list = await fetch("/api/projects/preview-rps-01/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        const activity = items.find((item) => item.activity_id === ${JSON.stringify(edit.activityId)});
        const history = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/scenario/merge/history").then((r) => r.json());
        return { duration: activity?.duration_value ?? null, history };
      })()`, { awaitPromise: true });
      // The API answers duration_value as a string; compare in string space.
      assert(String(witness.duration) === "8", `source activity ${edit.activityId} duration after merge: ${JSON.stringify(witness.duration)} (expected 8)`);
      const applied = (witness.history.merges ?? []).filter((entry) => entry.outcome === "applied");
      assert(applied.length >= 1, `merge history records no applied entry: ${JSON.stringify(witness.history)}`);
      await closeMenu(page);
      await capture(page, "s5-merge-outcome");
      return { dialogApplied: true, sourceDuration: witness.duration, appliedMerges: applied.length };
    });

    const s8 = await scenario("S8", "the Prior-to-merging baseline box leaves a real baseline in the source project", async () => {
      // DEC-008 lets one reflection merge once, and S5 has already merged the first,
      // so the baseline journey needs its own reflection and its own difference.
      await openRowMenu(page, "preview-rps-01");
      await clickMenuItem(page, "scenario.create-reflection");
      let secondId = null;
      for (let attempt = 0; attempt < 24 && !secondId; attempt += 1) {
        await sleep(500);
        const ids = (await page.evaluate(registerState)).rows.map((row) => row.id);
        secondId = ids.find((id) => !seededIds.includes(id) && id !== "preview-rps-01" && id !== reflectionId) ?? null;
      }
      assert(secondId, "no second reflection row appeared in the register");

      let staged = null;
      if (!managed?.database) {
        // Staging writes a cost row into the runtime's SQLite database, which only exists
        // when this probe owns the runtime it started.
        return { __skipped: "CUBI_PREVIEW_URL points at a runtime this probe does not own, so no cost row could be staged" };
      }
      staged = stageCostCurrency(managed.database);
      assert(staged.detected_currencies.length === 1 && staged.detected_currencies[0] === "USD",
        `the staged cost row must leave exactly one currency for the capture: ${JSON.stringify(staged)}`);

      const edited = await page.evaluate(`(async () => {
        const reflection = ${JSON.stringify(secondId)};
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
              duration_value: 12,
              duration_unit: activity.duration_unit ?? "d",
              wbs_id: activity.wbs_id,
              duration_type: activity.duration_type ?? "fixed",
              cost_account_id: activity.cost_account_id ?? null,
            }),
          },
        );
        return { ok: response.status === 200 || response.status === 201, status: response.status, activityId: activity.activity_id };
      })()`, { awaitPromise: true });
      assert(edited.ok, `second reflection activity PATCH failed: ${JSON.stringify(edited)}`);

      // The capture reads its currency from the project's own cost rows and refuses
      // BASELINE_CAPTURE_CURRENCY_REQUIRED when there are none (p6_baseline_capture's documented
      // rule, mirrored by tests/test_scenario_http_routes.py). The dialog renders no currency
      // field — setBaselineCurrency is reached only by the unit tests — so the witness stages the
      // cost row itself, through the product's assignment repository, in the runtime's own
      // temporary database.
      const before = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/preview-rps-01/p6/baselines");
        const body = await response.json().catch(() => ({}));
        return { status: response.status, names: (body.baselines ?? []).map((entry) => entry.baseline?.name ?? null) };
      })()`, { awaitPromise: true });
      assert(before.status === 200, `the source's baseline list could not be read: ${JSON.stringify(before)}`);

      await openRowMenu(page, secondId);
      await clickMenuItem(page, "scenario.preview-changes");
      await page.waitFor(
        `Boolean(document.querySelector("[data-scenario-merge-dialog][open]"))`,
        "baseline merge dialog",
        20000,
      );
      await sleep(700);
      const opened = await page.evaluate(dialogState);
      // Help p.22: the box is offered, unticked, and the naming rule is stated.
      assert(opened.baseline.checked === false && opened.baseline.disabled === false,
        `the baseline box must arrive unticked and usable: ${JSON.stringify(opened.baseline)}`);
      assert(opened.baseline.label === "Create a copy of the source project as a baseline",
        `baseline option label: ${JSON.stringify(opened.baseline.label)}`);
      assert(opened.baseline.note.includes("next available -B number"),
        `baseline naming note: ${JSON.stringify(opened.baseline.note)}`);

      const ticked = await page.evaluate(`(() => {
        const box = document.querySelector("[data-scenario-merge-dialog] [data-scenario-baseline-copy]");
        if (!box) return null;
        box.click();
        return box.checked;
      })()`);
      assert(ticked === true, `the baseline check box did not take the click: ${JSON.stringify(ticked)}`);
      await sleep(300);
      const shown = await page.evaluate(dialogState);
      assert(shown.baseline.checked === true, "the tick must survive the dialog's own re-render");
      await capture(page, "s8-baseline-box-ticked");

      const ending = await page.evaluate(`(async () => {
        document.querySelector("[data-scenario-merge-dialog] [data-scenario-merge]")?.click();
        const deadline = Date.now() + 30000;
        while (Date.now() < deadline) {
          const dialog = document.querySelector("[data-scenario-merge-dialog]");
          if (!dialog || !dialog.open) return { applied: true, notice: null };
          const notice = dialog.querySelector("[data-scenario-notice]")?.textContent?.trim() ?? "";
          if (notice && notice !== "Merging changes…") return { applied: false, notice };
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
        return { applied: null, notice: null };
      })()`, { awaitPromise: true });
      assert(ending.applied === true,
        `the baseline-bearing merge neither applied nor refused: ${JSON.stringify(ending)}`);

      const after = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/preview-rps-01/p6/baselines");
        const body = await response.json().catch(() => ({}));
        return { status: response.status, baselines: body.baselines ?? [] };
      })()`, { awaitPromise: true });
      assert(after.status === 200, `baselines read failed: ${JSON.stringify(after)}`);
      const names = after.baselines.map((entry) => entry.baseline?.name ?? null);
      const created = after.baselines
        .map((entry) => entry.baseline)
        .find((baseline) => baseline && !before.names.includes(baseline.name));
      // What the box promises is the product's: a baseline in the source project,
      // named after it with the next -B number, noting the reflection it guards.
      assert(created, `the apply created no readable baseline: before=${JSON.stringify(before.names)} after=${JSON.stringify(names)}`);
      assert(/ - B\d+$/.test(String(created.name)), `baseline name is not "<project> - Bx": ${JSON.stringify(created)}`);
      assert(/^B\d+(\.\d+)?$/.test(String(created.baseline_id)), `baseline id: ${JSON.stringify(created.baseline_id)}`);
      assert(created.baseline_type === "USER_SELECTED", `baseline type: ${JSON.stringify(created.baseline_type)}`);
      assert(String(created.notes ?? "").includes(secondId) && String(created.notes ?? "").includes("p.22"),
        `the baseline must name the reflection it was taken for: ${JSON.stringify(created.notes)}`);
      return { secondId, staged, baseline: created, editedActivityId: edited.activityId, namesBefore: before.names, namesAfter: names };
    });

    await scenario("S9", "a merged reflection refuses a second merge, and the page says so in words", async () => {
      // DEC-008 lets one reflection merge once. The rule is pinned over HTTP by
      // tests/test_scenario_http_routes.py (a second merge answers SCENARIO_ALREADY_MERGED
      // rather than re-deriving the diff); what has never been witnessed is what the
      // register *says* when a user does it. ClientError (apps/web/src/client.ts) carries
      // code / message_key / available_actions / details and no message, so the server's
      // own sentence never reached the screen and the notice was a bare code.
      if (s8.skipped) {
        return { __skipped: "S8 skipped its merge on this runtime, so there is no merged reflection to re-merge" };
      }
      const mergedId = s8.secondId;
      assert(typeof mergedId === "string" && mergedId, "S8 returned no second reflection id");
      const activityId = s8.editedActivityId;
      assert(typeof activityId === "string" && activityId, "S8 returned no edited activity id");

      const readSource = () => page.evaluate(`(async () => {
        const list = await fetch("/api/projects/preview-rps-01/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        const activity = items.find((item) => item.activity_id === ${JSON.stringify(activityId)});
        const history = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(mergedId)}) + "/scenario/merge/history").then((r) => r.json());
        const baselines = await fetch("/api/projects/preview-rps-01/p6/baselines").then((r) => r.json());
        return {
          duration: activity?.duration_value ?? null,
          merges: (history.merges ?? []).map((entry) => ({ outcome: entry.outcome, merge_id: entry.merge_id })),
          baselineNames: (baselines.baselines ?? []).map((entry) => entry.baseline?.name ?? null),
        };
      })()`, { awaitPromise: true });

      const beforeAttempt = await readSource();
      assert(beforeAttempt.merges.filter((entry) => entry.outcome === "applied").length === 1,
        `S8 must leave exactly one applied row before S9: ${JSON.stringify(beforeAttempt.merges)}`);

      await closeMenu(page);
      await openRowMenu(page, mergedId);
      await clickMenuItem(page, "scenario.preview-changes");
      // The refusal belongs to the preview door, so no dialog opens and the register's own
      // notice line carries the sentence. Poll for it instead of sleeping a fixed amount.
      let shown = null;
      for (let attempt = 0; attempt < 40 && !shown; attempt += 1) {
        await sleep(250);
        const state = await page.evaluate(registerState);
        if (state.notice && state.notice.state === "error") shown = state.notice;
      }
      assert(shown, `no error notice appeared for the second preview: ${JSON.stringify(await page.evaluate(registerState))}`);
      const dialogOpen = await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-scenario-merge-dialog]");
        return Boolean(dialog && dialog.open);
      })()`);
      assert(dialogOpen === false, "a merged reflection must not get a merge dialog");
      // The stable code stays in the sentence: it is what the journal, the audit event and
      // the tests name, and a localized reason must not paper over it (DEC-008).
      assert(shown.text.includes("SCENARIO_ALREADY_MERGED"), `notice lost the stable code: ${shown.text}`);
      assert(/already been merged/i.test(shown.text), `the refusal is a bare code, not a sentence: ${shown.text}`);
      assert(/Nothing was written/i.test(shown.text), `the notice must still say nothing was written: ${shown.text}`);

      // "Nothing was written" has to be true rather than claimed: the source keeps the
      // duration the first merge applied, the journal gains no row for the refused
      // attempt, and the baseline list is byte-for-byte what S8 left.
      const afterAttempt = await readSource();
      assert(String(afterAttempt.duration) === String(beforeAttempt.duration),
        `the refused preview changed the source activity: ${JSON.stringify(beforeAttempt.duration)} -> ${JSON.stringify(afterAttempt.duration)}`);
      assert(JSON.stringify(afterAttempt.merges) === JSON.stringify(beforeAttempt.merges),
        `a refused preview journalled something: ${JSON.stringify(beforeAttempt.merges)} -> ${JSON.stringify(afterAttempt.merges)}`);
      assert(JSON.stringify(afterAttempt.baselineNames) === JSON.stringify(beforeAttempt.baselineNames),
        `a refused preview changed the baselines: ${JSON.stringify(beforeAttempt.baselineNames)} -> ${JSON.stringify(afterAttempt.baselineNames)}`);
      await capture(page, "s9-second-merge-refused");
      // The refused preview answers 409 through the page's own fetch. That refusal is this
      // scenario's subject, not a regression, so it is tagged exactly as S7 tags its 403;
      // otherwise the bundle reads as an unexplained API failure.
      for (const failure of apiFailures) {
        if (failure.status === 409 && failure.url.includes(`/${mergedId}/scenario/merge/preview`)) {
          failure.expected = "S9: the no-second-merge refusal (DEC-008) is asserted, not a regression";
        }
      }
      return {
        notice: shown.text,
        journalRows: afterAttempt.merges.length,
        appliedMerges: afterAttempt.merges.filter((entry) => entry.outcome === "applied").length,
        sourceDuration: afterAttempt.duration,
        baselineNames: afterAttempt.baselineNames,
      };
    });

    await scenario("S6", "a reference-bundle row that stays personal still offers Create Reflection", async () => {
      await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-scenario-merge-dialog]");
        if (dialog) dialog.querySelector("[data-scenario-cancel]")?.click();
        return true;
      })()`);
      await sleep(400);
      const menu = await openRowMenu(page, "CUBI-REF-001");
      const item = menu.items.find((entry) => entry.command === "scenario.create-reflection");
      assert(item, `no scenario item on the row: ${JSON.stringify(menu.items)}`);
      // CUBI-REF-001 is seeded by the reference import bundle but never registered
      // in cubi_reference_project, so it is an ordinary personal row. The shared
      // classification is the registry's answer, not a project-id pattern (SC-05).
      assert(item.disabled === false, "CUBI-REF-001 is an owned project: its Create Reflection must be enabled");
      await capture(page, "s6-second-owned-row-menu");
      await closeMenu(page);
      return { item };
    });

    await scenario("S7", "a staged shared reference row is listed apart and refuses reflection read-only", async () => {
      if (!managed?.database) {
        // Staging writes the registry row into the runtime's SQLite database, which
        // only exists when this probe started its own managed runtime. Against an
        // external CUBI_PREVIEW_URL there is nothing to stage into.
        return { __skipped: "CUBI_PREVIEW_URL points at a runtime this probe does not own, so no local database could be staged" };
      }
      const staged = stageSharedReference(managed.database);
      // The register reads its shared rows at bootstrap, so re-enter the workspace
      // through the same navigation the journey already uses.
      await page.navigate(`${url}/app?view=live`);
      const reloaded = await openRegister(page);
      const sharedRow = reloaded.rows.find((row) => row.id === SHARED_PROJECT);
      assert(sharedRow, `staged shared row missing from the register: ${JSON.stringify(reloaded.rows.map((row) => row.id))}`);
      assert(sharedRow.sharedBadge, `the ${SHARED_PROJECT} row renders without .cp-project-shared-badge: ${JSON.stringify(sharedRow.cells)}`);
      const personalRow = reloaded.rows.find((row) => row.id === "CUBI-REF-001");
      assert(personalRow && personalRow.sharedBadge === false, "CUBI-REF-001 must stay an unbadged personal row");
      // The two lists the register merges, read from the same session the browser
      // holds: the shared build is listed apart and absent from the personal list.
      const lists = await page.evaluate(`(async () => {
        const ids = async (path) => {
          const payload = await fetch(path).then((response) => response.json());
          return (payload.projects ?? payload).map((row) => row.project_id ?? row.id ?? String(row));
        };
        return { shared: await ids("/api/shared-projects"), personal: await ids("/api/projects") };
      })()`, { awaitPromise: true });
      assert(lists.shared.includes(SHARED_PROJECT), `GET /api/shared-projects: ${JSON.stringify(lists.shared)}`);
      assert(!lists.personal.includes(SHARED_PROJECT), `GET /api/projects must not list the shared build: ${JSON.stringify(lists.personal)}`);
      await capture(page, "s7-shared-row-in-register");

      const menu = await openRowMenu(page, SHARED_PROJECT);
      const item = menu.items.find((entry) => entry.command === "scenario.create-reflection");
      assert(item, `no scenario item on the shared row: ${JSON.stringify(menu.items)}`);
      assert(item.disabled === true, `Create Reflection on a shared row must be disabled: ${JSON.stringify(item)}`);
      assert(item.reason === SHARED_READ_ONLY_REASON, `disabled reason: ${item.reason}`);
      await capture(page, "s7-shared-row-menu-disabled");
      const rowsBefore = reloaded.rows.length;
      // Even a forced click on the disabled control must not reach the create path.
      const forced = await page.evaluate(`(() => {
        const button = document.querySelector('.cp-context-menu-portal[data-context-menu-kind="project-row"] [data-activity-menu-command="scenario.create-reflection"]');
        if (!button) return "missing";
        button.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
        return Boolean(button.hasAttribute("disabled"));
      })()`);
      await sleep(1500);
      const afterForced = await page.evaluate(registerState);
      assert(forced === true, `the shared row's Create Reflection was not a disabled control: ${forced}`);
      assert(!afterForced.rows.find((row) => row.id === `${SHARED_PROJECT}-R1`), "a forced click created a reflection row");
      assert(afterForced.notice?.state !== "ok", `a forced click produced a success notice: ${JSON.stringify(afterForced.notice)}`);
      assert(afterForced.rows.length === rowsBefore, `register row count changed after the forced click: ${rowsBefore} -> ${afterForced.rows.length}`);
      await closeMenu(page);

      // The menu is not the only door: the service itself refuses the same source,
      // with the capability answer rather than a role denial (DEC-013). This session
      // signs in as the project-administrator persona, so a project grant exists.
      const refusal = await page.evaluate(`(async () => {
        const created = await fetch("/api/projects/${SHARED_PROJECT}/scenario/reflections", {
          method: "POST",
          headers: { "content-type": "application/json" },
          // Exactly the body the workspace's own ScenarioClient sends (DEC-011).
          body: JSON.stringify({}),
        });
        const payload = await created.json();
        const listed = await fetch("/api/projects/${SHARED_PROJECT}/scenario/reflections");
        const list = await listed.json();
        const personal = await fetch("/api/projects").then((response) => response.json());
        return {
          status: created.status,
          payload,
          listStatus: listed.status,
          reflections: Array.isArray(list.reflections) ? list.reflections : null,
          personalIds: (personal.projects ?? personal).map((row) => row.project_id ?? row.id ?? String(row)),
        };
      })()`, { awaitPromise: true });
      assert(refusal.status === 403, `service status for a shared source: ${refusal.status} ${JSON.stringify(refusal.payload)}`);
      assert(refusal.payload.code === "SCENARIO_SHARED_REFERENCE_READ_ONLY", `service code: ${JSON.stringify(refusal.payload)}`);
      assert(refusal.payload.message_key === "error.scenario_shared_reference_read_only", `message_key: ${refusal.payload.message_key}`);
      assert(refusal.payload.detail?.source_project_id === SHARED_PROJECT, `detail: ${JSON.stringify(refusal.payload.detail)}`);
      assert(!/project\.admin|permission/i.test(refusal.payload.message ?? ""), `the answer must not read as a role denial: ${refusal.payload.message}`);
      assert(refusal.listStatus !== 200 || (refusal.reflections ?? []).length === 0,
        `the refused source lists reflections: ${JSON.stringify(refusal.reflections)}`);
      assert(!refusal.personalIds.includes(`${SHARED_PROJECT}-R1`),
        "the refusal left a half-created reflection behind in the personal list");
      // The deliberate refusal is part of this scenario, not a regression.
      for (const failure of apiFailures) {
        if (failure.url.includes(`/${SHARED_PROJECT}/scenario/reflections`)) {
          failure.expected = "S7: the shared reference refusal is asserted, not a regression";
        }
      }
      return {
        staged,
        database: managed.database,
        sharedList: lists.shared,
        menuItems: menu.items,
        service: { status: refusal.status, code: refusal.payload.code, message: refusal.payload.message, detail: refusal.payload.detail },
        reflectionsAfter: refusal.reflections,
        registerRows: { before: rowsBefore, after: afterForced.rows.length },
      };
    });
  } catch (error) {
    threw = error;
    throw error;
  } finally {
    if (report) {
      writeFileSync(join(outDir, "projects-scenario-evidence.json"), JSON.stringify(report, null, 2));
      copyFileSync(join(outDir, "projects-scenario-evidence.json"), join(evidenceDir, "projects-scenario-evidence.json"));
      log(`\nEvidence: ${evidenceDir}`);
    }
    if (managed) managed.stop();
  }
  if (threw) throw threw;
}

main().then(
  () => {
    log("\nALL SCENARIOS PASSED");
    process.exit(0);
  },
  (error) => {
    log(`\nE2E FAILED: ${error?.message ?? error}`);
    log(`exceptions: ${JSON.stringify(exceptions, null, 2)}`);
    log(`apiFailures: ${JSON.stringify(apiFailures, null, 2)}`);
    log(`consoleErrors: ${JSON.stringify(consoleErrors, null, 2)}`);
    process.exit(1);
  },
);
