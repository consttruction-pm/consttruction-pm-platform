#!/usr/bin/env node
/**
 * Browser E2E for the Projects register's pp.24-25 (corpus 15651-15687) menu state (SC-12, DEC-014).
 *
 * G57535-02 printed p.25 of 61 lists five reasons the *Merge Reflection into Source
 * Project* entry is hidden — “Why don't I see the Merge Reflection into Source Project menu
 * option when I right click on a reflection project?” — and three it is disabled. SC-12
 * makes the register *ask the
 * merge service* instead of judging for itself, so this probe's subject is the agreement
 * between three doors that must never disagree: the row's context menu, the
 * ``GET /api/projects/{id}/scenario/menu-state`` answer, and the merge route the entry
 * would have opened.
 *
 * Nothing is mocked. It drives the real local full-stack preview: the reflection is
 * created by clicking the menu, the difference is made by a real PATCH edit, the merge is
 * applied through the dialog, the checkout lease is taken over the real
 * ``POST /api/projects/{id}/checkout`` route, and every menu state is read twice — once
 * from the JSON the service answered and once from the DOM the cached answer rendered.
 * A greyed item whose sentence did not come from the service fails here.
 *
 * S6 of the register-mount probe (projects-scenario-e2e.mjs) witnesses the same screen
 * before this unit's wiring; this file exists because that probe cannot see the p.25
 * *disabled* shapes, which are the half SC-12 adds.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/projects-scenario-menu-state-e2e.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs, which takes a free port and its own
 *   temp database and stops it in the teardown. The CI witness job builds and serves nothing itself by
 *   design, so a fixed address here would only tell the next reader to do the thing the runner cannot
 *   do. Set CUBI_PREVIEW_URL to attach to a preview you already serve; then nothing is booted and
 *   nothing is stopped.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const here = dirname(fileURLToPath(import.meta.url));
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
// The CI gate reads apps/web/e2e/artifacts/<the harness file name>, so the artifact folder has to
// carry the -e2e suffix this file has: run 50413514962 passed P1 and P2 and was still refused with
// no_evidence_json because it wrote beside where the verdict looks.
const outDir = join(artifactsDir, "projects-scenario-menu-state-e2e");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", "scenario-register-menu-state-2026-12-10");
// Both folders are created where they are written, in capture and in the report writer below.
// Created at module load they existed for a run that never wrote anything, and an empty
// artifact directory is exactly the shape the CI gate refuses as no_evidence_json - the
// verdict that hid this unit's real failure.

const SOURCE = "preview-rps-01";
const SHARED_PROJECT = "CUBI-DAM-001";
const SHARED_READ_ONLY_REASON = "Shared reference projects are read-only and cannot be reflected.";

// The sentences the service's codes become on screen. They are the English forms of
// ``sourceCheckedOutReason`` and ``alreadyMergedReason`` (apps/web/src/scenario-merge-dialog.ts),
// written here so a change to the words fails a witness rather than only a unit test.
const CHECKED_OUT_SENTENCE = "The source project is checked out, so the merge is refused until it is put back.";
const ALREADY_MERGED_SENTENCE =
  "This reflection has already been merged into its source project. A reflection merges once; create a new reflection to merge further changes.";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
// Responses the browser saw on the route the menu cache is filled from. The refresh round below
// waits on this instead of on a sleep, because a menu that is briefly stale is a timing question
// and a menu that never refreshes is a product one, and only a count separates them.
let menuStateAnswers = 0;
const scenarios = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  // `status` goes after the spread. A scenario body that returns its own `status` key - P5 reports the
  // HTTP answer it asserted on - used to overwrite the verdict word here, and the CI gate counts rows
  // whose status is exactly "pass", so a green browser leg would still have been refused.
  scenarios.push({ id, name, at: new Date().toISOString(), ...details, status });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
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
  // The register's columns come from the header list in workspace-view.ts:4073, and
  // that order has already moved once: SC-13's Source Project column (p.24 of 61, “select
  // Source Project and click to move the Source Project field into the Selected Options
  // column”) went in at index 2 and pushed Status from 6 to 7, so a hard cell index read the
  // Primary Calendar code instead. The status line is located by its header, so the next
  // insertion fails loudly with the header list rather than asserting the wrong column.
  const firstRow = document.querySelector("[data-project-row]");
  const headers = firstRow
    ? [...(((firstRow.closest("table") || { querySelectorAll: () => [] }).querySelectorAll("thead th")))].map((th) => (th.textContent || "").trim())
    : [];
  const statusIndex = headers.findIndex((header) => header === "Status" || header === "\u0648\u0636\u0639\u06cc\u062a");
  const rows = [...document.querySelectorAll("[data-project-row]")].map((row) => {
    const cells = [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim());
    return {
      id: row.dataset.projectRow,
      cells: cells,
      status: statusIndex >= 0 ? cells[statusIndex] : null,
      sharedBadge: Boolean(row.querySelector(".cp-project-shared-badge")),
    };
  });
  const notice = document.querySelector("[data-scenario-operation-notice]");
  return { rows, headers, statusIndex, notice: notice ? { state: notice.dataset.state, text: (notice.textContent || "").trim() } : null };
})()`;

const projectMenu = `(() => {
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
  const file = `projects-scenario-menu-state-e2e/${name}.png`;
  // page.screenshot writes straight into join(artifactsDir, name) with no mkdir of its own
  // (preview-e2e.mjs:2412), so the folder has to exist by the time the first one is taken.
  mkdirSync(outDir, { recursive: true });
  await page.screenshot(file);
  mkdirSync(evidenceDir, { recursive: true });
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
  const menu = await page.evaluate(projectMenu);
  assert(menu, `no project-row menu for ${projectId}`);
  return menu;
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

/** Read the row's menu answer the same way the register's client does (cookie session). */
async function readMenuState(page, projectId) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(projectId)}) + "/scenario/menu-state");
    return { status: response.status, payload: await response.json() };
  })()`, { awaitPromise: true });
}

/**
 * The menu item as the screen renders it after a change the page did not make.
 *
 * The register paints from a cache (workspace-view.ts:2471) and the right-click itself is
 * what asks the service for a fresh answer (workspace-view.ts:2583 -> main.ts:6374), so the
 * menu open at the moment of a change shows the answer the page already had and the next open
 * shows the answer the service just gave. That is the product's own stated contract, and
 * DEC-014 allows the cache to be briefly stale but never to invent an entry the service
 * refuses. So this takes one full probe round - open to fire the request, wait for its answer
 * to reach the browser, close, open - and the assertions in the scenario then read the menu
 * the refresh produced. Skipping the round would assert against a cache the harness knows is
 * old; asserting on the first open would demand the page discover an out-of-band write, which
 * no pp.24-25 clause asks of it and the synchronous menu was designed not to do.
 */
async function menuAfterChange(page, projectId) {
  await closeMenu(page);
  const asked = menuStateAnswers;
  await openRowMenu(page, projectId);
  await closeMenu(page);
  const deadline = Date.now() + 8000;
  while (menuStateAnswers === asked && Date.now() < deadline) await sleep(120);
  assert(menuStateAnswers > asked,
    `right-clicking ${projectId} never asked the service for a menu answer, so nothing was refreshed`);
  // The client stores the payload once the body parses; give that microtask its turn.
  await sleep(150);
  return openRowMenu(page, projectId);
}

async function openRegister(page, projectId = SOURCE) {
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

/** Stage the shared reference build in this runtime's own database (product's own store). */
function stageSharedReference(database) {
  const command = process.platform === "win32" ? { exe: "py", prefix: ["-3"] } : { exe: "python3", prefix: [] };
  const configured = process.env.CUBI_PYTHON?.trim();
  const exe = configured || command.exe;
  const prefix = configured ? [] : command.prefix;
  const run = spawnSync(exe, [...prefix, join(here, "stage-shared-reference.py"), "--database", database], {
    encoding: "utf8",
    env: { ...process.env, PYTHONIOENCODING: "utf-8" },
  });
  assert(run.status === 0, `shared reference staging failed (exit ${run.status}): ${(run.stdout || run.stderr || "").trim()}`);
  return (run.stdout ?? "").trim();
}

const dialogState = `(() => {
  const dialog = document.querySelector("[data-scenario-merge-dialog]");
  if (!dialog || !dialog.open) return null;
  const form = dialog.querySelector("[data-scenario-form]");
  return {
    heading: dialog.querySelector("h2")?.textContent?.trim() ?? null,
    marks: [...form.querySelectorAll("[data-scenario-mark]")].map((input) => ({ activityId: input.dataset.scenarioMark ?? null, checked: input.checked, disabled: input.disabled })),
    merge: { disabled: form.querySelector("[data-scenario-merge]")?.hasAttribute("disabled") ?? null },
    notice: (form.querySelector("[data-scenario-notice]")?.textContent || "").trim(),
  };
})()`;

async function main() {
  // One address, held in the module variable the boot guard reads. Trimming a local copy instead meant
  // an untrimmed CUBI_PREVIEW_URL reached the runtime, and every request the harness then sent was
  // built from a value the boot had not agreed to.
  baseUrl = baseUrl.replace(/\/$/, "");
  let threw = null;
  let report = null;
  let chrome = null;
  let page = null;
  try {
    // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
    // witnesses nothing at all. When the variable is set, ensurePreview attaches and stops nothing.
    witness = await ensurePreview(baseUrl, log);
    baseUrl = witness.baseUrl;
    log(`Preview runtime: ${baseUrl}`);
    const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
    assert(health.status === "ok", "preview health status");

    chrome = await launchChrome();
    page = new Page(chrome.cdp);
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
      if (target.includes("/scenario/menu-state")) menuStateAnswers += 1;
      if (target.includes("/api/") && params.response.status >= 400) {
        apiFailures.push({ status: params.response.status, url: target });
      }
    });

    report = {
      contract: "cubi-scenario-register-menu-state.v1",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      fixtures: {
        sharedReference: { script: "apps/web/e2e/stage-shared-reference.py", projectId: SHARED_PROJECT },
      },
      // The p.25 merge-failure notification (``prmReflectionMerge.log`` and its location in
      // the refusal) is not reachable through the browser on this composition: every
      // refusal the UI can drive is a guard refusal raised *before* the transaction, and
      // p.25's clause covers a merge that began and rolled back. It is pinned instead by
      // tests/test_scenario_merge.py (the file is written, named and handed to the caller)
      // and apps/web/src/scenario-merge-dialog.test.ts (the notice names the path, and
      // prints the reason instead when the temp area refused the write). Saying so here is
      // the honest record; the probe does not pretend to have driven it.
      limitations: {
        mergeFailureLogNotification: "no UI-reachable apply failure on the preview composition; witnessed by unit tests, not claimed here",
      },
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    const seeded = await openRegister(page);
    assert(seeded.rows.some((row) => row.id === SOURCE), `source row ${SOURCE} missing from the register`);

    await scenario("P1", "the menu-state route answers on the live runtime and the source row agrees with it", async () => {
      const answer = await readMenuState(page, SOURCE);
      assert(answer.status === 200, `menu-state status: ${answer.status} ${JSON.stringify(answer.payload)}`);
      const payload = answer.payload;
      assert(payload.contract_version === "cubi-scenario-menu-state.v1", `contract: ${payload.contract_version}`);
      assert(payload.kind === "scenario_menu_state", `kind: ${payload.kind}`);
      assert(payload.project_id === SOURCE && payload.tenant_id, `identity: ${JSON.stringify(payload).slice(0, 160)}`);
      // p.25's first hide reason: an ordinary project is not a reflection, so the merge
      // entry does not exist for it — and the menu must not offer one either.
      assert(payload.what_if_status === false, `what_if_status: ${payload.what_if_status}`);
      assert(payload.has_source_link === false, `has_source_link: ${payload.has_source_link}`);
      assert(payload.merge_reflection.visible === false, `merge entry for a source row: ${JSON.stringify(payload.merge_reflection)}`);
      assert(payload.merge_reflection.hidden_reason === "MENU_MERGE_HIDDEN_NOT_REFLECTION", `hidden_reason: ${payload.merge_reflection.hidden_reason}`);
      assert(payload.merge_reflection.enabled === false && payload.merge_reflection.blockers.length === 0,
        `a hidden entry is not a blocked one: ${JSON.stringify(payload.merge_reflection)}`);
      assert(payload.create_reflection.visible === true && payload.create_reflection.enabled === true,
        `create entry: ${JSON.stringify(payload.create_reflection)}`);
      const divergenceCodes = (payload.divergences ?? []).map((entry) => entry.code);
      for (const code of ["MENU_HIDE_GROUP_BAND_NODE", "MENU_HIDE_MULTI_PROJECT_SELECTION", "MENU_CREATE_EPS_NODE_SCOPE", "MENU_DISABLE_EXCLUSIVE_OPEN"]) {
        assert(divergenceCodes.includes(code), `pp.24-25 divergence ${code} not stated: ${JSON.stringify(divergenceCodes)}`); // corpus 15653-15685
      }
      const repeat = await readMenuState(page, SOURCE);
      assert(JSON.stringify(repeat.payload) === JSON.stringify(payload), "two menu reads of one row answered differently");

      const menu = await openRowMenu(page, SOURCE);
      assert(menu.label === "Project", `menu label: ${menu.label}`);
      assert(menu.items.length === 1 && menu.items[0].command === "scenario.create-reflection" && menu.items[0].disabled === false,
        `the source row's menu disagrees with the service: ${JSON.stringify(menu.items)}`);
      await capture(page, "p1-source-row-menu");
      await closeMenu(page);
      return { payload, menuItems: menu.items, repeatIdentical: true };
    });

    let reflectionId = null;
    await scenario("P2", "a reflection created in the menu is offered the merge entry because the service says it is unblocked", async () => {
      await openRowMenu(page, SOURCE);
      await clickMenuItem(page, "scenario.create-reflection");
      await page.waitFor(
        `Boolean(document.querySelector('[data-scenario-operation-notice][data-state="ok"]'))`,
        "reflection created notice",
        20000,
      );
      await sleep(900);
      const after = await page.evaluate(registerState);
      const row = after.rows.find((entry) => !seeded.rows.some((old) => old.id === entry.id));
      assert(row, `no new register row after the create: ${JSON.stringify(after.rows.map((entry) => entry.id))}`);
      reflectionId = row.id;
      assert(after.statusIndex >= 0, `the register exposes no Status header to find the cell in: ${JSON.stringify(after.headers)}`);
      assert((row.status ?? "").includes("What-If"), `new row status cell: ${row.status}`);

      const answer = await readMenuState(page, reflectionId);
      assert(answer.status === 200, `menu-state for the reflection: ${answer.status} ${JSON.stringify(answer.payload)}`);
      const payload = answer.payload;
      assert(payload.what_if_status === true && payload.has_source_link === true, `row shape: ${JSON.stringify(payload).slice(0, 200)}`);
      assert(payload.source_project_id === SOURCE, `source link: ${payload.source_project_id}`);
      assert(payload.link_status === "open", `link status: ${payload.link_status}`);
      assert(payload.merge_reflection.visible === true && payload.merge_reflection.enabled === true,
        `a fresh reflection must be offered the merge: ${JSON.stringify(payload.merge_reflection)}`);
      assert(payload.merge_reflection.hidden_reason === "" && payload.merge_reflection.blockers.length === 0,
        `blockers on a clear row: ${JSON.stringify(payload.merge_reflection)}`);
      assert(payload.merge_reflection.source?.project_id === SOURCE && payload.merge_reflection.source?.checkout_state === "checked_in",
        `source row in the answer: ${JSON.stringify(payload.merge_reflection.source)}`);

      const menu = await openRowMenu(page, reflectionId);
      const preview = menu.items.find((item) => item.command === "scenario.preview-changes");
      assert(preview, `the reflection row's menu has no merge entry: ${JSON.stringify(menu.items)}`);
      assert(preview.disabled === false && preview.reason === null, `enabled entry carrying a reason: ${JSON.stringify(preview)}`);
      assert(preview.text === "Preview Changes to Project", `entry label: ${preview.text}`);
      await capture(page, "p2-reflection-menu-enabled");
      await closeMenu(page);
      return { reflectionId, payload, menuItems: menu.items };
    });

    const checkout = await scenario("P3", "checking the source out greys the entry with the service's sentence, and the merge route refuses for the same reason", async () => {
      const rows = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects");
        return await response.json();
      })()`, { awaitPromise: true });
      const sourceRow = (rows.projects ?? []).find((entry) => entry.project_id === SOURCE);
      assert(sourceRow && typeof sourceRow.settings_revision === "number", `source row for the checkout: ${JSON.stringify(sourceRow)}`);
      const out = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(SOURCE)}) + "/checkout", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ checked_out: true, expected_revision: ${JSON.stringify(sourceRow.settings_revision)} }),
        });
        return { status: response.status, payload: await response.json() };
      })()`, { awaitPromise: true });
      assert(out.status === 200, `checkout status: ${out.status} ${JSON.stringify(out.payload)}`);
      const holder = out.payload.project?.checked_out_by ?? null;
      assert(typeof holder === "string" && holder, `the checkout route named no holder: ${JSON.stringify(out.payload)}`);

      const answer = await readMenuState(page, reflectionId);
      assert(answer.status === 200, `menu-state after the checkout: ${answer.status}`);
      const merge = answer.payload.merge_reflection;
      assert(merge.visible === true, `a checked-out source hides the entry instead of disabling it: ${JSON.stringify(merge)}`);
      assert(merge.enabled === false, `the entry stayed enabled: ${JSON.stringify(merge)}`);
      assert(merge.blockers[0]?.code === "SCENARIO_SOURCE_CHECKED_OUT", `blocker: ${JSON.stringify(merge.blockers)}`);
      assert(merge.blockers[0]?.detail?.holders?.source === holder,
        `the menu names a different holder than the checkout route: ${JSON.stringify(merge.blockers[0]?.detail)} vs ${holder}`);
      assert(merge.source?.checkout_state === "checked_out", `source state in the answer: ${JSON.stringify(merge.source)}`);

      // The screen must show the same answer, in the service's own words.
      const menu = await menuAfterChange(page, reflectionId);
      const preview = menu.items.find((item) => item.command === "scenario.preview-changes");
      assert(preview, `the merge entry disappeared instead of going grey: ${JSON.stringify(menu.items)}`);
      assert(preview.disabled === true, `the entry is clickable while the source is checked out: ${JSON.stringify(preview)}`);
      assert(preview.reason === CHECKED_OUT_SENTENCE, `the greyed entry's sentence: ${JSON.stringify(preview.reason)}`);
      await capture(page, "p3-checked-out-menu-disabled");
      await closeMenu(page);

      // The other door: the same session asking the merge route directly gets the same code.
      const refusal = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/scenario/merge/preview", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({}),
        });
        return { status: response.status, payload: await response.json() };
      })()`, { awaitPromise: true });
      assert(refusal.status === 409, `preview status while checked out: ${refusal.status} ${JSON.stringify(refusal.payload)}`);
      assert(refusal.payload.code === "SCENARIO_SOURCE_CHECKED_OUT", `preview code: ${JSON.stringify(refusal.payload)}`);
      assert(refusal.payload.details?.holders?.source === holder,
        `the refusal's details name a different holder than the menu: ${JSON.stringify(refusal.payload.details)}`);
      // The deliberate refusal is this scenario's subject, tagged exactly as the mount
      // probe tags S7's 403 and S9's 409, so the bundle reads clean rather than noisy.
      for (const failure of apiFailures) {
        if (failure.status === 409 && failure.url.includes(`/${reflectionId}/scenario/merge/preview`)) {
          failure.expected = "P3: the checkout refusal is asserted, not a regression";
        }
      }

      // Put it back: the grey must come off, which only a live read can do.
      const reRead = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(SOURCE)}));
        return await response.json();
      })()`, { awaitPromise: true });
      const revision = reRead.project?.settings_revision ?? reRead.settings_revision;
      assert(typeof revision === "number", `source row for the check-in: ${JSON.stringify(reRead).slice(0, 200)}`);
      const back = await page.evaluate(`(async () => {
        const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(SOURCE)}) + "/checkout", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ checked_out: false, expected_revision: ${JSON.stringify(revision)} }),
        });
        return { status: response.status, payload: await response.json() };
      })()`, { awaitPromise: true });
      assert(back.status === 200 && back.payload.project?.checkout_state === "checked_in",
        `check-in status: ${back.status} ${JSON.stringify(back.payload)}`);
      const cleared = await readMenuState(page, reflectionId);
      assert(cleared.payload.merge_reflection.enabled === true && cleared.payload.merge_reflection.blockers.length === 0,
        `the entry stayed grey after the source came back: ${JSON.stringify(cleared.payload.merge_reflection)}`);
      const afterMenu = await menuAfterChange(page, reflectionId);
      const revived = afterMenu.items.find((item) => item.command === "scenario.preview-changes");
      assert(revived?.disabled === false && revived?.reason === null, `the entry did not come back: ${JSON.stringify(revived)}`);
      await closeMenu(page);
      return { holder, blocker: merge.blockers[0], refusalCode: refusal.payload.code, enabledAgain: cleared.payload.merge_reflection.enabled };
    });

    await scenario("P4", "a merged reflection's entry goes disabled with the once-only sentence, and reading the menu writes nothing", async () => {
      // A freshly copied reflection is identical to its source, so the merge needs a real
      // difference first — the same PATCH endpoint the activity editor uses.
      const edit = await page.evaluate(`(async () => {
        const list = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        items.sort((a, b) => String(a.activity_id).localeCompare(String(b.activity_id)));
        const activity = items[0];
        if (!activity) return { ok: false };
        const response = await fetch(
          "/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/p6/activities/" + encodeURIComponent(activity.activity_id),
          {
            method: "PATCH",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({
              contract_version: "p6-activity-master-api.v1",
              expected_revision: activity.record_revision,
              duration_value: 9,
            }),
          },
        );
        return { ok: response.status === 200 || response.status === 201, status: response.status, activityId: activity.activity_id };
      })()`, { awaitPromise: true });
      assert(edit.ok === true, `the reflection edit failed: ${JSON.stringify(edit)}`);

      await openRowMenu(page, reflectionId);
      await clickMenuItem(page, "scenario.preview-changes");
      await page.waitFor(`Boolean(document.querySelector("[data-scenario-merge-dialog][open]"))`, "merge dialog", 20000);
      await sleep(700);
      const dialog = await page.evaluate(dialogState);
      assert(dialog?.marks?.length >= 1 && dialog.marks.every((mark) => mark.checked), `dialog marks: ${JSON.stringify(dialog?.marks)}`);
      assert(dialog.merge.disabled === false, `Merge Changes disabled: ${JSON.stringify(dialog.merge)}`);
      await page.evaluate(`(() => {
        document.querySelector("[data-scenario-merge-dialog] [data-scenario-merge]")?.click();
        return true;
      })()`);
      const ending = await page.evaluate(`(async () => {
        const deadline = Date.now() + 20000;
        while (Date.now() < deadline) {
          const open = document.querySelector("[data-scenario-merge-dialog]");
          if (!open || !open.open) return { applied: true, notice: null };
          const notice = open.querySelector("[data-scenario-notice]")?.textContent?.trim() ?? "";
          if (notice && notice !== "Merging changes…") return { applied: false, notice };
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
        return { applied: null, notice: null };
      })()`, { awaitPromise: true });
      assert(ending.applied === true, `the merge neither applied nor refused: ${JSON.stringify(ending)}`);

      const answer = await readMenuState(page, reflectionId);
      assert(answer.status === 200, `menu-state after the merge: ${answer.status}`);
      const payload = answer.payload;
      assert(payload.link_status === "merged", `link status after the merge: ${payload.link_status}`);
      assert(payload.merge_reflection.visible === true, `the merged row's entry vanished instead of going grey: ${JSON.stringify(payload.merge_reflection)}`);
      assert(payload.merge_reflection.enabled === false, `a merged reflection is still mergeable: ${JSON.stringify(payload.merge_reflection)}`);
      assert(payload.merge_reflection.blockers[0]?.code === "SCENARIO_ALREADY_MERGED", `blocker: ${JSON.stringify(payload.merge_reflection.blockers)}`);
      assert(payload.merge_reflection.blockers[0]?.detail?.status === "merged", `blocker detail: ${JSON.stringify(payload.merge_reflection.blockers[0]?.detail)}`);
      assert(payload.merge_reflection.blockers[0]?.detail?.merged_by, `the blocker names no actor: ${JSON.stringify(payload.merge_reflection.blockers[0]?.detail)}`);

      const menu = await menuAfterChange(page, reflectionId);
      const preview = menu.items.find((item) => item.command === "scenario.preview-changes");
      assert(preview, `DEC-008's second merge removed the entry instead of disabling it: ${JSON.stringify(menu.items)}`);
      assert(preview.disabled === true, `a merged reflection's entry is still clickable: ${JSON.stringify(preview)}`);
      assert(preview.reason === ALREADY_MERGED_SENTENCE, `the once-only sentence: ${JSON.stringify(preview.reason)}`);
      await capture(page, "p4-merged-menu-disabled");

      // DEC-014's other half: a menu read is an observation, not an event. Three reads of
      // a row whose answer is a refusal must add no journal row and change no source cell.
      const before = await page.evaluate(`(async () => {
        const history = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/scenario/merge/history").then((r) => r.json());
        const list = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(SOURCE)}) + "/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        const activity = items.find((item) => item.activity_id === ${JSON.stringify(edit.activityId)});
        return { merges: (history.merges ?? []).map((entry) => [entry.outcome, entry.merge_id].join("|")), duration: activity?.duration_value ?? null };
      })()`, { awaitPromise: true });
      for (let attempt = 0; attempt < 3; attempt += 1) {
        const again = await readMenuState(page, reflectionId);
        assert(JSON.stringify(again.payload) === JSON.stringify(payload), `the ${attempt + 2}nd menu read answered differently: ${JSON.stringify(again.payload).slice(0, 200)}`);
      }
      const after = await page.evaluate(`(async () => {
        const history = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(reflectionId)}) + "/scenario/merge/history").then((r) => r.json());
        const list = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(SOURCE)}) + "/p6/activities").then((r) => r.json());
        const items = (list.activities ?? []).map((item) => item.activity).filter(Boolean);
        const activity = items.find((item) => item.activity_id === ${JSON.stringify(edit.activityId)});
        return { merges: (history.merges ?? []).map((entry) => [entry.outcome, entry.merge_id].join("|")), duration: activity?.duration_value ?? null };
      })()`, { awaitPromise: true });
      assert(JSON.stringify(after.merges) === JSON.stringify(before.merges), `menu reads journalled something: ${JSON.stringify(before.merges)} -> ${JSON.stringify(after.merges)}`);
      assert(String(after.duration) === String(before.duration), `menu reads changed the source: ${before.duration} -> ${after.duration}`);
      assert(String(after.duration) === "9", `the applied merge did not reach the source: ${after.duration}`);
      await closeMenu(page);
      return {
        reflectionId,
        blocker: payload.merge_reflection.blockers[0],
        menuItems: menu.items,
        journalRows: { before: before.merges.length, after: after.merges.length },
        sourceDuration: after.duration,
      };
    });

    await scenario("P5", "a shared reference row's menu answer can only take entries away", async () => {
      if (!witness?.runtime?.database) {
        return { __skipped: "CUBI_PREVIEW_URL points at a runtime this probe does not own, so no local database could be staged" };
      }
      stageSharedReference(witness.runtime.database);
      await page.navigate(`${baseUrl}/app?view=live`);
      const reloaded = await openRegister(page);
      const sharedRow = reloaded.rows.find((row) => row.id === SHARED_PROJECT);
      assert(sharedRow?.sharedBadge, `the staged shared row is missing or unbadged: ${JSON.stringify(reloaded.rows.map((row) => row.id))}`);

      const answer = await readMenuState(page, SHARED_PROJECT);
      // pp.24-25 (corpus 15652-15687) hide/disable rules cannot invent an entry the register
      // would not otherwise show: either the service refuses the row outright, or it answers
      // with a create it does not enable. Anything else would widen the menu beyond the
      // read-only rule.
      const widened = answer.status === 200
        && answer.payload.create_reflection?.enabled === true
        && answer.payload.merge_reflection?.visible !== false;
      assert(!widened, `the menu answer widened a shared row: ${answer.status} ${JSON.stringify(answer.payload).slice(0, 240)}`);

      const menu = await openRowMenu(page, SHARED_PROJECT);
      const item = menu.items.find((entry) => entry.command === "scenario.create-reflection");
      assert(item, `no scenario item on the shared row: ${JSON.stringify(menu.items)}`);
      assert(item.disabled === true && item.reason === SHARED_READ_ONLY_REASON, `shared row entry: ${JSON.stringify(item)}`);
      assert(!menu.items.some((entry) => entry.command === "scenario.preview-changes"),
        `a shared row was offered a merge entry: ${JSON.stringify(menu.items)}`);
      await capture(page, "p5-shared-row-menu");
      for (const failure of apiFailures) {
        if (failure.url.includes(`/${SHARED_PROJECT}/scenario/menu-state`)) {
          failure.expected = "P5: the shared row's refusal is the asserted answer, not a regression";
        }
      }
      await closeMenu(page);
      return { answerStatus: answer.status, payload: answer.status === 200 ? answer.payload : answer.payload?.code, menuItems: menu.items };
    });

    const untagged = apiFailures.filter((failure) => !failure.expected);
    assert(untagged.length === 0, `unexpected API failures: ${JSON.stringify(untagged)}`);
    assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions)}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors)}`);
  } catch (error) {
    threw = error;
    if (!report) {
      // A death before the report object exists still owes the gate an artifact. Without this the run
      // leaves an empty folder and reads as no_evidence_json, which is the shape that hid this unit's
      // real failure (a page evaluation that threw in P3) behind a harness verdict about missing files.
      report = {
        contract: "cubi-scenario-register-menu-state.v1",
        baseUrl,
        gitHead: gitHead(),
        testedCodeSha,
        capturedAt: new Date().toISOString(),
        harnessError: String(error?.stack ?? error?.message ?? error),
      };
    }
    throw error;
  } finally {
    // The preview is this harness's own process and temp database, and CI will not clean them up, so
    // they go first: the release precedes the stamp and the write, which is the teardown order
    // apps/web/e2e/witness-boot.test.mjs reads on every converted harness. Everything the report
    // carries was collected during the scenarios, so nothing here needs a live runtime.
    if (witness) await witness.stop();
    if (page?.cdp) page.cdp.close();
    if (chrome?.stop) await chrome.stop();
    if (report) {
      // The counters come from the shared stamp, the same rule the CI gate applies, so the bundle and
      // the verdict cannot disagree about what passed.
      stampWitnessReport(report, scenarios);
      report.skipped = scenarios.filter((entry) => entry.status === "skipped").length;
      // This journey drives deliberate refusals and tags them - P3's refusal on the merge preview
      // and P5's read-only answer on the shared row. The CI gate pushes a problem for every entry
      // left in apiFailures, so the tagged rows move to their own key at write time, the split
      // projects-scenario-e2e.mjs makes. An empty apiFailures then means nothing unexpected answered
      // 4xx/5xx, and a green leg cannot read RED for correct behaviour.
      const expected = apiFailures.filter((entry) => entry.expected);
      const unexpected = apiFailures.filter((entry) => !entry.expected);
      report.expectedApiFailures = expected;
      report.apiFailures = unexpected;
      mkdirSync(outDir, { recursive: true });
      writeFileSync(join(outDir, "projects-scenario-menu-state-evidence.json"), JSON.stringify(report, null, 2));
      mkdirSync(evidenceDir, { recursive: true });
      copyFileSync(join(outDir, "projects-scenario-menu-state-evidence.json"), join(evidenceDir, "projects-scenario-menu-state-evidence.json"));
      log(`\nEvidence: ${evidenceDir}`);
      log(`status ${report.status} pass ${report.passed} nonpass ${report.failed} `
        + `skipped ${report.skipped} exceptions ${exceptions.length} `
        + `consoleErrors ${consoleErrors.length} apiFailures ${unexpected.length} `
        + `expected ${expected.length}`);
    }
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
