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
 * Usage:
 *   node e2e/projects-scenario-e2e.mjs            # starts its own runtime
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 node e2e/projects-scenario-e2e.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, startManagedRuntime } from "./preview-e2e.mjs";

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
    gridEmpty: Boolean(dialog.querySelector(".cp-scenario-grid-empty")),
    xer: {
      disabled: Boolean(form.querySelector(".cp-scenario-prior-option.is-disabled input[disabled]")),
      reason: form.querySelector(".cp-scenario-prior-option.is-disabled")?.getAttribute("title") ?? null,
    },
    baseline: {
      checked: form.querySelector("[data-scenario-baseline-copy]")?.checked ?? null,
      disabled: form.querySelector("[data-scenario-baseline-copy]")?.disabled ?? null,
    },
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
      contract: "cubi-scenario-register-mount.v1",
      baseUrl: url,
      gitHead: gitHead(),
      capturedAt: new Date().toISOString(),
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
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1200);
    // The preview may start in the user's preferred locale; the journey's
    // English labels are asserted against an explicit English workspace.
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
      assert(
        menu.items.length === 1
        && menu.items[0].command === "scenario.preview-changes"
        && menu.items[0].text === "Preview Changes to Project"
        && menu.items[0].disabled === false,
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

    await scenario("S6", "another owned row still offers Create Reflection; the shared refusal is noted honestly", async () => {
      await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-scenario-merge-dialog]");
        if (dialog) dialog.querySelector("[data-scenario-cancel]")?.click();
        return true;
      })()`);
      await sleep(400);
      const menu = await openRowMenu(page, "CUBI-REF-001");
      const item = menu.items.find((entry) => entry.command === "scenario.create-reflection");
      assert(item, `no scenario item on the row: ${JSON.stringify(menu.items)}`);
      assert(item.disabled === false, "CUBI-REF-001 is an owned project: its Create Reflection must be enabled");
      await capture(page, "s6-second-owned-row-menu");
      await closeMenu(page);
      // The read-only refusal branch is unit-tested
      // (workspace-view.test.ts: a shared reference project row refuses with an
      // honest reason). The preview runtime seeds no shared reference project
      // (cubi_reference_project is never inserted by fixtures), so that branch
      // has no browser surface to witness here; recording that fact instead of
      // pretending a browser witness exists.
      scenarios.push({
        id: "S7",
        name: "a shared reference row refuses reflection with the read-only reason",
        status: "skipped",
        at: new Date().toISOString(),
        reason: "the preview runtime seeds no shared reference project (cubi_reference_project is never populated), so the branch is covered by the unit test, not by a browser witness",
      });
      return { item };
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
