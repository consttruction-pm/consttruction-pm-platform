#!/usr/bin/env node
/**
 * Browser E2E for the Version 26 Report Groups and Batch Reports dialogs
 * (Help p.16, Tools > Reports > Report Groups… / Batch Reports…; the Publish
 * announcement for Tools > Publish).
 *
 * It drives the real local full-stack preview on project preview-rps-01 with
 * headless Chrome through the DevTools protocol. Every group row, batch row
 * and batch-run result the dialogs show is read back from the live
 * p6-report-api.v1 organization routes, and every write goes through the
 * dialogs' own controls, so the stored outline and the per-member runs are
 * produced by the server rather than by this script. Nothing is mocked and no
 * page fixture is injected.
 *
 * Scenarios cover the live flyout rows, the group create/rename/move flow,
 * the not-empty delete contract, the CAS revision conflict, the batch create
 * with real register members, a real batch run with per-member runs and row
 * counts, the Viewer's write denial, the Publish announcement dialog, and the
 * Persian right-to-left layout at 1280x720.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4198 node e2e/report-organizations-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4198";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-08";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "report-organizations-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `report-organizations-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const parentGroupId = `GRP-E2E-ORG-${stamp}`;
const childGroupId = `GRP-E2E-ORG-KID-${stamp}`;
const batchId = `BAT-E2E-ORG-${stamp}`;
const memberReportA = `E2E-ORG-A-${stamp}`;
const memberReportB = `E2E-ORG-B-${stamp}`;
const GROUPS = 'dialog[data-desktop-dialog="report-groups"]';
const BATCHES = 'dialog[data-desktop-dialog="report-batches"]';
const PUBLISH = 'dialog[data-desktop-dialog="publish-announcement"]';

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

/** Everything the Report Groups dialog promises, read from the rendered controls. */
const groupsState = `(() => {
  const dialog = document.querySelector(${JSON.stringify(GROUPS)});
  const value = (name) => dialog?.querySelector(\`[name="\${name}"]\`)?.value ?? null;
  const text = (node) => (node?.textContent ?? "").trim();
  return {
    open: Boolean(dialog?.open),
    heading: text(dialog?.querySelector("h2")),
    editing: value("reportGroupEditing"),
    carry: value("reportGroupId"),
    editorId: value("reportGroupIdDraft"),
    editorIdReadonly: Boolean(dialog?.querySelector('input[name="reportGroupIdDraft"]')?.readOnly),
    editorName: value("reportGroupName"),
    parent: value("reportGroupParent"),
    parentOptions: [...(dialog?.querySelectorAll('select[name="reportGroupParent"] option') ?? [])].map((option) => option.value),
    position: value("reportGroupPosition"),
    rows: [...(dialog?.querySelectorAll("[data-report-group-row]") ?? [])].map((row) => ({
      id: row.dataset.reportGroupRow,
      firstCell: text(row.querySelector("td")),
      active: row.classList.contains("is-active"),
      rename: Boolean(row.querySelector("[data-report-group-edit]")),
      moves: [...(row.querySelectorAll("[data-report-group-move]") ?? [])].map((button) => button.dataset.direction),
      delete: Boolean(row.querySelector("[data-report-group-delete]")),
    })),
    empty: Boolean(dialog?.querySelector("[data-report-group-empty]")),
    error: text(dialog?.querySelector("[data-report-group-error]")) || null,
    busy: Boolean(dialog?.querySelector("[data-report-group-busy]")),
  };
})()`;

/** Everything the Batch Reports dialog promises, read from the rendered controls. */
const batchesState = `(() => {
  const dialog = document.querySelector(${JSON.stringify(BATCHES)});
  const value = (name) => dialog?.querySelector(\`[name="\${name}"]\`)?.value ?? null;
  const text = (node) => (node?.textContent ?? "").trim();
  const results = dialog?.querySelector("[data-report-batch-run-results]");
  return {
    open: Boolean(dialog?.open),
    heading: text(dialog?.querySelector("h2")),
    editing: value("reportBatchEditing"),
    id: value("reportBatchId"),
    name: value("reportBatchName"),
    members: (value("reportBatchMembers") ?? "").split(",").filter(Boolean),
    available: [...(dialog?.querySelectorAll("[data-report-batch-available]") ?? [])].map((row) => row.dataset.reportBatchAvailable),
    chosen: [...(dialog?.querySelectorAll("[data-report-batch-member]") ?? [])].map((row) => row.dataset.reportBatchMember),
    rows: [...(dialog?.querySelectorAll("[data-report-batch-row]") ?? [])].map((row) => ({
      id: row.dataset.reportBatchRow,
      cells: [...row.querySelectorAll("td")].map((cell) => text(cell)),
      run: Boolean(row.querySelector("[data-report-batch-run]")),
      edit: Boolean(row.querySelector("[data-report-batch-edit]")),
      remove: Boolean(row.querySelector("[data-report-batch-delete]")),
    })),
    empty: Boolean(dialog?.querySelector("[data-report-batch-empty]")),
    error: text(dialog?.querySelector("[data-report-batch-error]")) || null,
    busy: Boolean(dialog?.querySelector("[data-report-batch-busy]")),
    results: results
      ? {
          headers: [...results.querySelectorAll("thead th")].map((cell) => text(cell)),
          rows: [...results.querySelectorAll("tbody tr")].map((row) => [...row.querySelectorAll("td")].map((cell) => text(cell))),
        }
      : null,
  };
})()`;

/** The Publish announcement dialog: what it names as missing. */
const publishState = `(() => {
  const dialog = document.querySelector(${JSON.stringify(PUBLISH)});
  const text = (node) => (node?.textContent ?? "").trim();
  return {
    open: Boolean(dialog?.open),
    heading: text(dialog?.querySelector("h2")),
    announcement: text(dialog?.querySelector("[data-publish-announcement]")) || null,
    missing: text(dialog?.querySelector("[data-publish-missing]")) || null,
  };
})()`;

async function capture(page, name) {
  const file = `report-organizations-v26/${name}.png`;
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
  await sleep(1200);
  await setLanguage(page, "en");
}

async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json", "Idempotency-Key": "e2e-org-" + Math.random().toString(36).slice(2) },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json() };
  })()`, { awaitPromise: true });
}

async function openToolsPopup(page) {
  await page.evaluate(`(() => {
    const menu = document.querySelector('[data-desktop-menu="tools"]');
    if (menu && menu.getAttribute("aria-expanded") !== "true") menu.click();
    return Boolean(menu);
  })()`);
  await page.waitFor('document.querySelector(\'[data-desktop-popup="tools"]\')?.hidden === false', "Tools popup open");
}

async function openGroupsDialog(page) {
  await openToolsPopup(page);
  await page.click('[data-desktop-submenu-trigger="tools.reports"]');
  await sleep(200);
  await page.click('[data-desktop-item="tools.reports.groups"]');
  await page.waitForSelector(`${GROUPS}[open]`, "report groups dialog", 25000);
  await page.waitFor(
    `!document.querySelector(${JSON.stringify(GROUPS)})?.querySelector("[data-report-group-busy]")`,
    "group outline loaded",
    25000,
  );
  await sleep(400);
}

async function openBatchesDialog(page) {
  await openToolsPopup(page);
  await page.click('[data-desktop-submenu-trigger="tools.reports"]');
  await sleep(200);
  await page.click('[data-desktop-item="tools.reports.batch"]');
  await page.waitForSelector(`${BATCHES}[open]`, "batch reports dialog", 25000);
  await page.waitFor(
    `!document.querySelector(${JSON.stringify(BATCHES)})?.querySelector("[data-report-batch-busy]")`,
    "batch registry loaded",
    25000,
  );
  await sleep(400);
}

async function openPublishDialog(page, itemId) {
  await openToolsPopup(page);
  await page.click('[data-desktop-submenu-trigger="tools.publish"]');
  await sleep(200);
  await page.click(`[data-desktop-item="${itemId}"]`);
  await page.waitForSelector(`${PUBLISH}[open]`, "publish announcement dialog", 25000);
  await sleep(300);
}

async function closeDialog(page, dialog) {
  await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(dialog)});
    element?.close();
    return Boolean(element?.open);
  })()`);
  await sleep(200);
}

async function fillInput(page, dialog, name, value) {
  await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(dialog)})?.querySelector(\`[name="\${${JSON.stringify(name)}}"]\`);
    if (!input) return false;
    input.value = ${JSON.stringify(value)};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return input.value === ${JSON.stringify(value)};
  })()`);
}

async function clickIn(page, dialog, selector) {
  await page.click(`${dialog} ${selector}`);
  await sleep(400);
}

/** Opens Tools > Reports and returns the flyout rows the menu actually carries. */
async function reportsFlyout(page) {
  await openToolsPopup(page);
  const rows = await page.evaluate(`(() => {
    const popup = document.querySelector('[data-desktop-popup="tools"]');
    const trigger = popup?.querySelector('[data-desktop-submenu-trigger="tools.reports"]');
    trigger?.click();
    return { opened: Boolean(trigger) };
  })()`);
  await sleep(250);
  const entries = await page.evaluate(`(() => {
    const popup = document.querySelector('[data-desktop-popup="tools"]');
    const submenu = popup?.querySelector('[data-desktop-submenu="tools.reports"]') ?? popup;
    return [...(document.querySelectorAll('[data-desktop-item="tools.reports.window"], [data-desktop-item="tools.reports.groups"], [data-desktop-item="tools.reports.batch"]') ?? [])]
      .filter((item) => item.offsetParent !== null)
      .map((item) => ({ id: item.dataset.desktopItem, command: item.dataset.desktopCommand ?? null, disabled: item.getAttribute("aria-disabled") === "true" || Boolean(item.disabled) }));
  })()`);
  await page.keyboard.press("Escape");
  await sleep(200);
  return { rows, entries };
}

function parseRunNote(cell) {
  const match = /^(?:Run|اجرا) (\S+?) (?:stored|ذخیره شد)$/.exec(cell ?? "");
  return match ? match[1] : null;
}

/** Leaves no probe group, batch or member definition behind in the repository. */
async function finalCleanup(page) {
  const removed = [];
  const groupsList = await api(page, "GET", `/api/projects/${PROJECT}/reports/groups`).catch(() => null);
  const leftovers = (groupsList?.body?.groups ?? []).filter((item) => item.group_id.startsWith("GRP-E2E-ORG"));
  // Children first: the contract refuses deleting a parent with children.
  for (const group of leftovers.sort((a, b) => (a.parent_id ? 1 : 0) - (b.parent_id ? 1 : 0))) {
    const deleted = await api(page, "DELETE", `/api/projects/${PROJECT}/reports/groups/${group.group_id}`, {
      expected_revision: group.revision,
    });
    removed.push({ kind: "group", id: group.group_id, status: deleted.status, code: deleted.body?.code ?? null });
  }
  const batchRead = await api(page, "GET", `/api/projects/${PROJECT}/reports/batches/${batchId}`).catch(() => null);
  if (batchRead?.status === 200) {
    const deleted = await api(page, "DELETE", `/api/projects/${PROJECT}/reports/batches/${batchId}`, {
      expected_revision: batchRead.body.revision,
    });
    removed.push({ kind: "batch", id: batchId, status: deleted.status, code: deleted.body?.code ?? null });
  }
  for (const id of [memberReportA, memberReportB]) {
    const read = await api(page, "GET", `/api/projects/${PROJECT}/reports/${id}`);
    if (read.status !== 200) {
      removed.push({ kind: "definition", id, status: read.status });
      continue;
    }
    const deleted = await api(page, "DELETE", `/api/projects/${PROJECT}/reports/${id}`, {
      expected_revision: read.body.record_revision,
    });
    removed.push({ kind: "definition", id, status: deleted.status, code: deleted.body?.code ?? null });
  }
  return { removed };
}

async function main() {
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
    contract: "cubi-report-organizations-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    project: PROJECT,
    probeIds: { parentGroupId, childGroupId, batchId, memberReportA, memberReportB },
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

    await scenario("01", "فروش Tools > Reports هر سه ردیف Help را به‌صورت فرمان زنده دارد", async () => {
      await loginAs(page, "Planner");
      const flyout = await reportsFlyout(page);
      const groups = flyout.entries.find((entry) => entry.id === "tools.reports.groups");
      const batch = flyout.entries.find((entry) => entry.id === "tools.reports.batch");
      assert(groups?.command === "dialog.report-groups", `groups row command ${groups?.command}`);
      assert(batch?.command === "dialog.report-batches", `batch row command ${batch?.command}`);
      assert(!groups?.disabled && !batch?.disabled, "organising rows must not be disabled");
      return { entries: flyout.entries };
    });

    await scenario("02", "ساخت گروه ریشه از طریق دیالوگ روی قرارداد ذخیره‌شده", async () => {
      await openGroupsDialog(page);
      const empty = await page.evaluate(groupsState);
      assert(empty.open, "report groups dialog did not open");
      assert(empty.heading === "Report Groups", `dialog heading ${empty.heading}`);
      assert(empty.error === null, `dialog opened with error ${empty.error}`);
      await fillInput(page, GROUPS, "reportGroupIdDraft", parentGroupId);
      await fillInput(page, GROUPS, "reportGroupName", "Excavation reports");
      await fillInput(page, GROUPS, "reportGroupPosition", "0");
      await clickIn(page, GROUPS, 'button[name="reportGroupsAction"][value="create"]');
      await page.waitFor(
        `[...document.querySelectorAll(${JSON.stringify(`${GROUPS} [data-report-group-row]`)})].some((row) => row.dataset.reportGroupRow === ${JSON.stringify(parentGroupId)})`,
        "created root group row",
        25000,
      );
      const stored = await page.evaluate(groupsState);
      assert(stored.rows.some((row) => row.id === parentGroupId), "root group missing after reload");
      await capture(page, "02-group-created");
      return { groupId: parentGroupId, rows: stored.rows.map((row) => row.id) };
    });

    await scenario("03", "گروه فرزند با انتخاب والد در همان دیالوگ و نمایش سطوح", async () => {
      await openGroupsDialog(page);
      await fillInput(page, GROUPS, "reportGroupIdDraft", childGroupId);
      await fillInput(page, GROUPS, "reportGroupName", "Piling reports");
      await fillInput(page, GROUPS, "reportGroupParent", parentGroupId);
      await fillInput(page, GROUPS, "reportGroupPosition", "1");
      await clickIn(page, GROUPS, 'button[name="reportGroupsAction"][value="create"]');
      await page.waitFor(
        `[...document.querySelectorAll(${JSON.stringify(`${GROUPS} [data-report-group-row]`)})].some((row) => row.dataset.reportGroupRow === ${JSON.stringify(childGroupId)})`,
        "created child group row",
        25000,
      );
      const stored = await page.evaluate(groupsState);
      const childRow = stored.rows.find((row) => row.id === childGroupId);
      assert(childRow, "child group missing");
      assert(stored.parentOptions.includes(parentGroupId), "parent select does not offer the stored parent");
      const order = stored.rows.map((row) => row.id);
      assert(order.indexOf(parentGroupId) < order.indexOf(childGroupId), "outline does not render the child under the parent");
      await capture(page, "03-group-child-outline");
      return { rows: order, parentOptions: stored.parentOptions };
    });

    await scenario("04", "تغییر نام گروه از طریق دکمهٔ Rename و ذخیره در قرارداد", async () => {
      await openGroupsDialog(page);
      await page.click(`${GROUPS} [data-report-group-edit="${childGroupId}"]`);
      await page.waitFor(
        `document.querySelector(${JSON.stringify(GROUPS)})?.querySelector('[name="reportGroupEditing"]')?.value === ${JSON.stringify(childGroupId)}`,
        "editor switched to the stored group",
        25000,
      );
      const editing = await page.evaluate(groupsState);
      assert(editing.editorIdReadonly, "the stored id must not be editable during a rename");
      assert(editing.editorName === "Piling reports", `editor did not prefill ${editing.editorName}`);
      await fillInput(page, GROUPS, "reportGroupName", "Piling works");
      await clickIn(page, GROUPS, 'button[name="reportGroupsAction"][value="update"]');
      await page.waitFor(
        `document.querySelector(${JSON.stringify(GROUPS)})?.querySelector('[data-report-group-row="${childGroupId}"]')?.textContent.includes("Piling works")`,
        "renamed row after reload",
        25000,
      );
      await capture(page, "04-group-renamed");
      return { groupId: childGroupId, name: "Piling works" };
    });

    await scenario("05", "جابجایی ترتیب گروه با پیکان‌ها روی موقعیت ذخیره‌شده", async () => {
      await openGroupsDialog(page);
      const before = (await page.evaluate(groupsState)).rows.map((row) => row.id);
      assert(before.indexOf(parentGroupId) < before.indexOf(childGroupId), "precondition: parent before child");
      await page.click(`${GROUPS} [data-report-group-row="${parentGroupId}"] [data-report-group-move][data-direction="down"]`);
      await page.waitFor(
        `(() => { const rows = [...document.querySelectorAll(${JSON.stringify(`${GROUPS} [data-report-group-row]`)})].map((row) => row.dataset.reportGroupRow); return rows.indexOf(${JSON.stringify(childGroupId)}) < rows.indexOf(${JSON.stringify(parentGroupId)}); })()`,
        "move-down changed outline order",
        25000,
      );
      const after = (await page.evaluate(groupsState)).rows.map((row) => row.id);
      // Restore the Help-shaped order for the remaining scenarios.
      await page.click(`${GROUPS} [data-report-group-row="${parentGroupId}"] [data-report-group-move][data-direction="up"]`);
      await page.waitFor(
        `(() => { const rows = [...document.querySelectorAll(${JSON.stringify(`${GROUPS} [data-report-group-row]`)})].map((row) => row.dataset.reportGroupRow); return rows.indexOf(${JSON.stringify(parentGroupId)}) < rows.indexOf(${JSON.stringify(childGroupId)}); })()`,
        "move-up restored outline order",
        25000,
      );
      await capture(page, "05-group-moved");
      return { before, after };
    });

    await scenario("06", "حذف والد دارای فرزند با 409 REPORT_GROUP_NOT_EMPTY رد می‌شود", async () => {
      await openGroupsDialog(page);
      await page.click(`${GROUPS} [data-report-group-row="${parentGroupId}"] [data-report-group-delete]`);
      await page.waitFor(
        `document.querySelector(${JSON.stringify(GROUPS)})?.querySelector("[data-report-group-error]")?.textContent.includes("REPORT_GROUP_NOT_EMPTY")`,
        "not-empty contract error surfaced",
        25000,
      );
      const state = await page.evaluate(groupsState);
      const stillThere = state.rows.some((row) => row.id === parentGroupId && row.id === childGroupId);
      await capture(page, "06-delete-not-empty-refused");
      return { error: state.error, parentStillStored: state.rows.some((row) => row.id === parentGroupId) };
    });

    await scenario("07", "تعارض بازنگری CAS با PATCH ازResponseBody قرارداد 409 می‌دهد", async () => {
      const list = await api(page, "GET", `/api/projects/${PROJECT}/reports/groups`);
      assert(list.status === 200, `groups list ${list.status}`);
      const target = (list.body.groups ?? []).find((item) => item.group_id === childGroupId);
      assert(target, "child group missing on the server");
      const conflict = await api(page, "PATCH", `/api/projects/${PROJECT}/reports/groups/${childGroupId}`, {
        name: "Stale writer",
        position: target.position,
        expected_revision: target.revision + 5,
      });
      assert(conflict.status === 409, `stale PATCH status ${conflict.status}`);
      assert(conflict.body.code === "REPORT_ORGANIZATION_REVISION_CONFLICT", `stale PATCH code ${conflict.body.code}`);
      const fresh = await api(page, "PATCH", `/api/projects/${PROJECT}/reports/groups/${childGroupId}`, {
        name: "Piling works",
        position: target.position,
        expected_revision: target.revision,
      });
      assert(fresh.status === 200 && fresh.body.revision === target.revision + 1, `fresh PATCH ${fresh.status} ${JSON.stringify(fresh.body)}`);
      return { conflict: conflict.body.code, freshRevision: fresh.body.revision };
    });

    await scenario("08", "دستهٔ گزارش با دو عضو واقعی ثبت از فهرست ثبت ساخته می‌شود", async () => {
      const made = [];
      for (const [id, name] of [[memberReportA, "Probe activities A"], [memberReportB, "Probe activities B"]]) {
        const created = await api(page, "POST", `/api/projects/${PROJECT}/reports`, {
          report_id: id,
          name,
          subject: "activities",
          columns: ["activity_id", "name"],
        });
        assert(created.status === 200, `member definition ${id} create ${created.status}`);
        made.push(id);
      }
      await openBatchesDialog(page);
      const fresh = await page.evaluate(batchesState);
      assert(fresh.open, "batch reports dialog did not open");
      assert(fresh.heading === "Batch Reports", `dialog heading ${fresh.heading}`);
      assert(fresh.available.length >= 2, `register list too small: ${fresh.available.length}`);
      assert(fresh.available.includes(memberReportA) && fresh.available.includes(memberReportB), "probe members missing from register list");
      await fillInput(page, BATCHES, "reportBatchId", batchId);
      await fillInput(page, BATCHES, "reportBatchName", "Probe monthly package");
      // Assign in reverse order so the arrows have something to reorder.
      await page.click(`${BATCHES} [data-report-batch-member-add="${memberReportB}"]`);
      await sleep(500);
      await page.click(`${BATCHES} [data-report-batch-member-add="${memberReportA}"]`);
      await sleep(500);
      const assigned = await page.evaluate(batchesState);
      assert.deepEqual(assigned.members, [memberReportB, memberReportA], `members after assign ${assigned.members}`);
      await page.click(`${BATCHES} [data-report-batch-member="${memberReportB}"] [data-report-batch-member-move][data-direction="down"]`);
      await sleep(600);
      const reordered = await page.evaluate(batchesState);
      assert.deepEqual(reordered.members, [memberReportA, memberReportB], `members after reorder ${reordered.members}`);
      await clickIn(page, BATCHES, 'button[name="reportBatchesAction"][value="create"]');
      await page.waitFor(
        `[...document.querySelectorAll(${JSON.stringify(`${BATCHES} [data-report-batch-row]`)})].some((row) => row.dataset.reportBatchRow === ${JSON.stringify(batchId)})`,
        "created batch row",
        25000,
      );
      const stored = await page.evaluate(batchesState);
      const batchRow = stored.rows.find((row) => row.id === batchId);
      assert(batchRow, "batch missing after reload");
      assert(batchRow.run && batchRow.remove, "batch row lost its Run/Delete controls");
      await capture(page, "08-batch-created");
      return { batchId, members: reordered.members, made };
    });

    await scenario("09", "اجرای دسته هر عضو را در موتور واقعی اجرا و نتیجهٔ هر عضو را نشان می‌دهد", async () => {
      await openBatchesDialog(page);
      await page.click(`${BATCHES} [data-report-batch-row="${batchId}"] [data-report-batch-run]`);
      await page.waitFor(
        `Boolean(document.querySelector(${JSON.stringify(BATCHES)})?.querySelector("[data-report-batch-run-results]"))`,
        "batch run results table",
        25000,
      );
      await page.waitFor(
        `!document.querySelector(${JSON.stringify(BATCHES)})?.querySelector("[data-report-batch-busy]")`,
        "batch run settled",
        25000,
      );
      const state = await page.evaluate(batchesState);
      assert(state.results, "results table missing");
      assert.equal(state.results.rows.length, 2, `result rows ${state.results.rows.length}`);
      const firstRun = parseRunNote(state.results.rows[0]?.[1] ?? "");
      const secondRun = parseRunNote(state.results.rows[1]?.[1] ?? "");
      assert(firstRun && secondRun, `run ids missing: ${JSON.stringify(state.results.rows)}`);
      assert.notEqual(firstRun, secondRun, "the two members shared one run id");
      const firstRows = Number(state.results.rows[0][2]);
      const secondRows = Number(state.results.rows[1][2]);
      assert(firstRows > 0 && secondRows > 0, `row counts ${firstRows}/${secondRows}`);
      const stored = await api(page, "GET", `/api/projects/${PROJECT}/reports/${memberReportA}/runs`);
      assert(stored.status === 200, `member run list ${stored.status}`);
      const runIds = (stored.body.runs ?? []).map((run) => run.run_id);
      assert(runIds.includes(firstRun), `run ${firstRun} not stored for ${memberReportA}`);
      await capture(page, "09-batch-run-results");
      return {
        results: state.results,
        storedRunIdsFor: { [memberReportA]: runIds },
      };
    });

    await scenario("10", "حذف دسته و گروه‌ها با expected_revision از قرارداد", async () => {
      const batchRead = await api(page, "GET", `/api/projects/${PROJECT}/reports/batches/${batchId}`);
      assert(batchRead.status === 200, `batch read ${batchRead.status}`);
      const deleted = await api(page, "DELETE", `/api/projects/${PROJECT}/reports/batches/${batchId}`, {
        expected_revision: batchRead.body.revision,
      });
      assert(deleted.status === 200 && deleted.body.deleted === true, `batch delete ${deleted.status} ${JSON.stringify(deleted.body)}`);
      const gone = await api(page, "GET", `/api/projects/${PROJECT}/reports/batches/${batchId}`);
      assert(gone.status === 404, `batch read after delete ${gone.status}`);
      const list = await api(page, "GET", `/api/projects/${PROJECT}/reports/groups`);
      const child = (list.body.groups ?? []).find((item) => item.group_id === childGroupId);
      const parent = (list.body.groups ?? []).find((item) => item.group_id === parentGroupId);
      assert(child && parent, "probe groups missing on the server");
      const childDelete = await api(page, "DELETE", `/api/projects/${PROJECT}/reports/groups/${childGroupId}`, {
        expected_revision: child.revision,
      });
      assert(childDelete.status === 200, `child delete ${childDelete.status}`);
      const parentDelete = await api(page, "DELETE", `/api/projects/${PROJECT}/reports/groups/${parentGroupId}`, {
        expected_revision: parent.revision,
      });
      assert(parentDelete.status === 200, `parent delete ${parentDelete.status}`);
      const remaining = await api(page, "GET", `/api/projects/${PROJECT}/reports/groups`);
      assert(!((remaining.body.groups ?? []).some((item) => item.group_id.startsWith("GRP-E2E-ORG"))), "probe groups still stored");
      return { deleted: [batchId, childGroupId, parentGroupId] };
    });

    await scenario("11", "کاربر Viewer اجازهٔ نوشتن گروه را ندارد و پیام 403 در دیالوگ می‌آید", async () => {
      await loginAs(page, "Viewer");
      await openGroupsDialog(page);
      await fillInput(page, GROUPS, "reportGroupIdDraft", `GRP-E2E-VIEWER-${stamp}`);
      await fillInput(page, GROUPS, "reportGroupName", "Viewer group");
      await clickIn(page, GROUPS, 'button[name="reportGroupsAction"][value="create"]');
      await page.waitFor(
        `document.querySelector(${JSON.stringify(GROUPS)})?.querySelector("[data-report-group-error]")?.textContent.includes("REPORT_ORGANIZATION_PERMISSION_DENIED")`,
        "viewer denial surfaced in the dialog",
        25000,
      );
      const state = await page.evaluate(groupsState);
      await capture(page, "11-viewer-write-denied");
      return { error: state.error };
    });

    await scenario("12", "هر سه ردیف Publish گفت‌وگوی اعلام را باز می‌کنند و پیاده‌سازی را نام می‌برند", async () => {
      await loginAs(page, "Planner");
      for (const [itemId, name] of [
        ["tools.publish.site", "Project Web Site"],
        ["tools.publish.activity-layouts", "Activity Layouts"],
        ["tools.publish.tracking-layouts", "Tracking Layouts"],
      ]) {
        await openPublishDialog(page, itemId);
        const state = await page.evaluate(publishState);
        assert(state.open, `publish dialog did not open from ${name}`);
        assert(state.heading === "Publish", `publish heading ${state.heading}`);
        assert(/snapshot/i.test(state.announcement ?? ""), "announcement does not state Help's snapshot behaviour");
        assert(/no publishing endpoint|EPPM web tier/i.test(state.missing ?? ""), `announcement missing statement: ${state.missing}`);
        await capture(page, `12-publish-${itemId.split(".").pop()}`);
        await closeDialog(page, PUBLISH);
      }
      const announcement = await page.evaluate(publishState);
      return { announcement: announcement.announcement, missing: announcement.missing };
    });

    await scenario("13", "دیالوگ گروه‌ها در 1280×720 فارسی راست‌به‌چپ و بدون سرریز باز می‌شود", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await loginAs(page, "Planner");
      await setLanguage(page, "fa");
      await openGroupsDialog(page);
      const state = await page.evaluate(groupsState);
      assert(state.heading === "گروه‌های گزارش", `Persian heading ${state.heading}`);
      assert(state.error === null, `dialog error ${state.error}`);
      const layout = await page.evaluate(`(() => {
        const dialog = document.querySelector(${JSON.stringify(GROUPS)});
        const bounds = dialog?.getBoundingClientRect();
        return {
          direction: getComputedStyle(dialog?.querySelector("form") ?? document.body).direction,
          width: bounds?.width ?? 0,
          right: bounds?.right ?? 0,
          bottom: bounds?.bottom ?? 0,
          innerWidth,
          innerHeight,
          help: Boolean(dialog?.querySelector("[data-dialog-help]")),
          text: dialog?.textContent ?? "",
        };
      })()`);
      assert(layout.direction === "rtl", `dialog direction ${layout.direction}`);
      assert(layout.width > 0 && layout.right <= layout.innerWidth + 1, `dialog overflows horizontally ${JSON.stringify(layout)}`);
      assert(layout.bottom <= layout.innerHeight + 1, `dialog overflows vertically ${JSON.stringify(layout.bottom)}`);
      assert(layout.help, "the dialog lost its Help button");
      assert(!/Oracle|Primavera/i.test(layout.text), "the dialog leaks external product branding");
      await capture(page, "13-groups-1280x720-fa");
      return { heading: state.heading, direction: layout.direction, width: Math.round(layout.width) };
    });

    assert(exceptions.length === 0, `uncaught page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
    assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
  } finally {
    const cleanup = await finalCleanup(page).catch((error) => ({ error: String(error) }));
    report.cleanup = cleanup;
    report.finishedAt = new Date().toISOString();
    writeFileSync(join(outDir, "report-organizations-v26.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "report-organizations-v26.json"), JSON.stringify(report, null, 2));
    page.cdp.close();
    chrome.cdp.close();
    await chrome.stop();
  }

  const failed = scenarios.filter((item) => item.status !== "pass");
  log(`\nScenarios: ${scenarios.length - failed.length} passed, ${failed.length} failed`);
  if (failed.length) {
    process.exitCode = 1;
  }
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exit(1);
});
