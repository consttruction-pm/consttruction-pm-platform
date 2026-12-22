#!/usr/bin/env node
/**
 * Row 90 / SC-41 - the delete refusals, witnessed in the browser instead of read off the window.
 *
 * Row 89 landed `DELETE /api/projects/<id>` and walked the success path: right-click, the window,
 * p.24's answer, the register's repaint. It left three sentences of that command unwitnessed in a
 * browser. The window *claims* "a shared reference project is never deleted"
 * (`apps/web/src/project-delete-dialog.ts`, Help p.24's own guarantee) and the register paints the
 * shared row's Delete disabled (`apps/web/src/workspace-view.ts:3189`), and both of those claims were
 * asserted by unit tests. But on the served preview the refusal branch could never run: the shared
 * gate is scoped to the DAM build identity `CUBI-DAM-001` (`src/construction_pm/preview/storage.py:946`)
 * while the preview seeds the three `CUBI-REF-00x` builds instead, so no row was ever registered.
 * That is exactly the shape Line 2 wrote `apps/web/e2e/stage-shared-reference.py` for, and this
 * harness uses that instrument rather than inventing a fourth way to seed a registry row.
 *
 * The oracle is written twice, deliberately:
 *   - the refusal the route answers (`/api/projects/CUBI-DAM-001` DELETE -> 403 and its code);
 *   - the register's own row list, the shared list read again, and the project's own readable state.
 * A 403 that still removed the row, or a row that survives while the register drops it, fails here.
 * The refusal is also compared against a control: a project this session owns deletes in the very
 * same runtime, so the shared refusal cannot be quietly re-labelled as "the verb is broken".
 *
 * Six scenarios witness the refusals themselves: the shared row's painted shape, the administrator's refused
 * delete and the row's survival, the control delete that proves the refusal is about the registry row, the
 * session-less refusal, the viewer's refusal (a different wall answering first), and the Persian register saying
 * the same disabled reason in the page's own words. A seventh witnesses what row 91 had to leave to Python: the
 * served Admin > Security Profiles dialog does list Chapter 8's *Delete Projects* box at project scope, ticked
 * on exactly one seeded profile, while the notice at the top of the same dialog counts zero privileges applied
 * to the signed-in persona — and the grant that would change that answers 404, because a persona is not a
 * directory row. So the box is servable and unassignable here; the 403 it decides is witnessed by
 * tests/test_project_delete_privilege_gate_v26.py.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/project-delete-refusal-v26.mjs
 *
 * Boots its own full-stack preview through e2e/witness-boot.mjs, stages the shared build into that
 * runtime's own temporary database, and stops the runtime first in the finally. Set CUBI_PREVIEW_URL
 * to attach to a preview you already serve; then nothing is booted, nothing is staged, and the
 * staging step refuses rather than pretending.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const here = dirname(fileURLToPath(import.meta.url));
const outDir = join(artifactsDir, "project-delete-refusal-v26");
mkdirSync(outDir, { recursive: true });

const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07"];
const STAMP = Date.now().toString(36).toUpperCase();
const ADMIN = "Project administrator";
const VIEWER = "Viewer";
/** Chapter 8's box (G57530-01 p. 68), which row 91 shows the served dialog listing but not assigning. */
const BOX = "project.delete_projects";
/** The only seeded project profile that carries the box, and one that does not. */
const HOLDER = "sp-project-superuser";
const PLAIN = "sp-project-read-only";
/** Line 2's instrument stages exactly this id; the preview's shared gate only ever answers for it. */
const SHARED = "CUBI-DAM-001";
/** The seeded row every persona opens first, so the workspace is on screen before the register is. */
const SEALED = "preview-rps-01";
/** The administration surface of that row, which is where the two dialogs in scenario 07 live. */
const ADMIN_API = `/api/projects/${SEALED}/administration`;
/** Ids no other harness writes, so a leftover row can never be mistaken for this run's fixture. */
const CTRL = `W90-CTRL-${STAMP}`;

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const reads = [];
let current = "boot";
let report = null;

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
  current = id;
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
  const file = `project-delete-refusal-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/* ------------------------------------------------------------------ *
 * The seams this row needs
 * ------------------------------------------------------------------ */

/** One fetch from inside the served page, so the session cookie is the browser's and not a copy. */
async function rest(page, method, path, body = null, { anonymous = false } = {}) {
  const answer = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: ${body ? '{ "Content-Type": "application/json" }' : "{}"},
      body: ${body === null ? "undefined" : JSON.stringify(JSON.stringify(body))},
      credentials: ${anonymous ? '"omit"' : '"same-origin"'},
      redirect: "manual",
    });
    let json = null;
    try { json = await response.json(); } catch { json = null; }
    return {
      status: response.status,
      code: json?.code ?? null,
      message_key: json?.message_key ?? null,
      deleted: json?.deleted ?? null,
      removed: json?.result?.removed ?? null,
      projects: Array.isArray(json?.projects) ? json.projects.map((row) => row.project_id) : null,
      events: Array.isArray(json?.events) ? json.events.map((row) => row.action ?? row.kind ?? "event") : null,
    };
  })()`, { awaitPromise: true });
  reads.push({ scenario: current, method, path, anonymous: Boolean(anonymous), status: answer.status, code: answer.code });
  return answer;
}

async function loginAs(page, label) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
      { awaitPromise: true },
    );
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector(`[data-project-id="${SEALED}"]`, "project selection");
  await page.click(`[data-project-id="${SEALED}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1200);
}

async function openRegister(page) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="project"]')];
    const button = buttons.find((item) => item.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "the Projects menu button is missing");
  await page.waitForSelector("tr[data-project-row]", "the Projects register rows");
  await sleep(500);
}

/** A full reload, which is how the register honestly learns about a row staged outside the page. */
async function reloadRegister(page, locale = "en") {
  await page.navigate(`${baseUrl}/app?view=live`, "form", "workspace reload");
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
  await sleep(900);
  await pinWorkspaceLanguage(page, locale);
  await openRegister(page);
}

async function registerIds(page) {
  return page.evaluate(`(() => [...document.querySelectorAll("tr[data-project-row]")]
    .map((row) => row.getAttribute("data-project-row")))()`);
}

/** Right-click a register row and read the menu the operator is offered. */
async function rowMenu(page, projectId) {
  const items = await page.evaluate(`(() => {
    const row = document.querySelector('tr[data-project-row="${projectId}"]');
    if (!row) return { missing: true };
    const rect = row.getBoundingClientRect();
    row.dispatchEvent(new MouseEvent("contextmenu", {
      bubbles: true, cancelable: true, clientX: rect.left + 12, clientY: rect.top + 6,
    }));
    const menu = document.querySelector('[data-context-menu-kind="project-row"]');
    if (!menu) return { missing: false, empty: true, items: [] };
    return {
      missing: false,
      empty: false,
      items: [...menu.querySelectorAll("[data-activity-menu-command]")].map((button) => ({
        command: button.dataset.activityMenuCommand,
        label: (button.querySelector(".cp-context-text")?.textContent || button.textContent || "").trim(),
        disabled: button.hasAttribute("disabled") || button.disabled === true,
        reason: button.getAttribute("title") || "",
        separator: Boolean(button.previousElementSibling?.classList?.contains("cp-context-separator")),
      })),
    };
  })()`);
  assert(!items?.missing, `register row ${projectId} is not on the page`);
  assert(!items?.empty, "right-click produced no menu at all");
  return items.items;
}

async function dismissMenu(page) {
  await page.evaluate(`(() => {
    document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    document.body.click();
    return true;
  })()`);
  await sleep(200);
}

/** What the shared row looks like: the badge the register paints and the delete entry's state. */
async function sharedRowShape(page, projectId) {
  return page.evaluate(`(() => {
    const row = document.querySelector('tr[data-project-row="${projectId}"]');
    if (!row) return null;
    const badge = row.querySelector("span.cp-project-shared-badge");
    const cells = [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim());
    return {
      cells,
      badge: badge ? (badge.textContent || "").trim() : null,
      badgeTitle: badge?.getAttribute("title") ?? null,
      selected: row.getAttribute("data-project-selected"),
    };
  })()`);
}

async function dialogOpen(page) {
  return page.evaluate(`(() => Boolean(document.querySelector("[data-project-delete-dialog]")))()`);
}

async function clickMenuCommand(page, command) {
  const clicked = await page.evaluate(`(() => {
    const menu = document.querySelector('[data-context-menu-kind="project-row"]');
    const button = menu?.querySelector('[data-activity-menu-command="${command}"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `the register menu offered no "${command}" row to click`);
  await sleep(250);
}

/* ------------------------------------------------------------------ *
 * Staging the shared build, with Line 2's own instrument
 * ------------------------------------------------------------------ */

function pythonCommand() {
  const configured = process.env.CUBI_PYTHON?.trim();
  if (configured) return { executable: configured, prefix: [] };
  if (process.platform === "win32") return { executable: "py", prefix: ["-3"] };
  return { executable: "python3", prefix: [] };
}

/**
 * Register the DAM build through `e2e/stage-shared-reference.py`, which writes through the product's
 * own store and SQLite reference journal. Only the managed boot can be staged: a preview someone else
 * serves has a database this harness must not write, so the attach path refuses out loud.
 */
function stageSharedReference(database) {
  assert(database, "STAGING_TARGET_UNKNOWN: CUBI_PREVIEW_URL attaches to a preview this harness must not write");
  const command = pythonCommand();
  const script = join(here, "stage-shared-reference.py");
  const run = spawnSync(command.executable, [...command.prefix, script, "--database", database], {
    encoding: "utf8",
    env: { ...process.env, PYTHONIOENCODING: "utf-8" },
  });
  const stdout = (run.stdout ?? "").trim();
  const stderr = (run.stderr ?? "").trim();
  assert(
    run.status === 0,
    `shared reference staging failed (exit ${run.status}): ${stdout || stderr || command.executable}`,
  );
  return stdout;
}

/* ------------------------------------------------------------------ *
 * The seams scenario 07 needs: the served Security Profiles dialog
 * ------------------------------------------------------------------ */

/** Administration > Security Profiles (G57530-01 pp. 76-78), opened the way the menu opens it. */
async function openSecurityProfiles(page) {
  const found = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="administration"]');
    if (!trigger) return false;
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return true;
  })()`);
  assert(found, "the administration menu is missing from the served shell");
  await sleep(300);
  let clicked = false;
  for (let attempt = 0; attempt < 12 && !clicked; attempt += 1) {
    clicked = await page.evaluate(`(() => {
      const item = document.querySelector('[data-desktop-command="admin.security"]');
      if (!item || item.disabled || !item.getClientRects().length) return false;
      item.click();
      return true;
    })()`);
    if (!clicked) await sleep(200);
  }
  assert(clicked, "Administration > Security Profiles is missing, hidden or disabled");
  await page.waitFor(
    'Boolean(document.querySelector("[data-administration-page] [data-admin-tab]"))',
    "the administration window's tabs",
    90000,
  );
  await page.click('[data-administration-page] [data-admin-tab="security"]');
  await page.waitFor(
    'document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab === "security"',
    "the Security Profiles tab to be the active one",
    60000,
  );
  await page.waitFor(
    'Boolean(document.querySelector("[data-admin-security-scope]")) || Boolean(document.querySelector("[data-admin-security-error]"))',
    "the profile scope switch or its failure notice",
    30000,
  );
  const broken = await page.evaluate('document.querySelector("[data-admin-security-error]")?.textContent ?? ""');
  assert(!broken, `the served Security Profiles dialog reports ${JSON.stringify(broken)}`);
  await sleep(400);
}

async function pickScope(page, scope) {
  await page.click(`[data-admin-security-scope="${scope}"]`);
  await page.waitFor(
    `document.querySelector('[data-admin-security-scope="${scope}"]')?.getAttribute("aria-pressed") === "true"`,
    `the ${scope} profile list`,
    30000,
  );
  await sleep(400);
}

async function pickProfile(page, profileId) {
  await page.click(`[data-admin-security-profile="${profileId}"]`);
  await page.waitFor(
    `document.querySelector('[data-admin-security-profile="${profileId}"]')?.getAttribute("aria-current") === "true"`,
    `the ${profileId} profile to be the selected one`,
    30000,
  );
  await sleep(300);
}

/** What the dialog shows for Chapter 8's box on the profile that is currently selected. */
function readBox(page) {
  return page.evaluate(`(() => {
    const input = document.querySelector('[data-admin-privilege="${BOX}"]');
    const row = input?.closest("[data-admin-priv-row]") ?? null;
    const active = document.querySelector("[data-admin-security-scope].is-active");
    return {
      present: Boolean(input),
      checked: input ? input.checked === true : null,
      disabled: input ? input.disabled === true : null,
      title: row?.getAttribute("title") ?? "",
      label: (row?.textContent ?? "").replace(/\\s+/g, " ").trim().slice(0, 60),
      scope: active?.getAttribute("data-admin-security-scope") ?? null,
      selected: document.querySelector("[data-admin-security-profile][aria-current='true']")
        ?.getAttribute("data-admin-security-profile") ?? null,
    };
  })()`);
}

/* ------------------------------------------------------------------ *
 * The walk
 * ------------------------------------------------------------------ */

async function main() {
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const staged = stageSharedReference(witness.runtime?.database);
  log(`witness: ${staged} (database ${witness.runtime?.database ?? "external"})`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Network.enable", {});
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push({ scenario: current, text: params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception" });
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push({ scenario: current, text: (params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" ") });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (!url.includes("/api/")) return;
    const status = params.response?.status ?? 0;
    if (status < 400) return;
    apiFailures.push({ scenario: current, status, url: url.replace(baseUrl, "").split("?")[0] });
  });

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
    await loginAs(page, ADMIN);

    report = {
      contract: "cubi-project-delete-refusal-v26.v1",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      helpAuthority: {
        readOnlyShared: "engineering-v26 pages.txt:26363, printed \"Page 34 of 49\" = PDF p.488 (the Delete Projects box)",
        sourceDelete: "pages.txt:15648-15649, printed footer \"Page 24 of 61\"",
        listedApart: "pages.txt:28021-28043 (EPS-level codes reach a shared build; the build itself stays read-only)",
      },
      staging: { instrument: "apps/web/e2e/stage-shared-reference.py", projectId: SHARED },
      fixtures: { shared: SHARED, control: CTRL, sealed: SEALED },
      scenarios,
      screenshots,
      reads,
      exceptions,
      consoleErrors,
      apiFailures,
    };

    await reloadRegister(page);
    assert((await registerIds(page)).includes(SHARED), "the staged shared build is not a register row after a reload");

    await scenario("01", "the shared row is painted as shared and its Delete is disabled with a reason", async () => {
      const shape = await sharedRowShape(page, SHARED);
      assert(shape, `no register row for ${SHARED}`);
      assert(shape.badge === "Shared", `shared badge ${JSON.stringify(shape.badge)}`);
      assert(/read-only/i.test(shape.badgeTitle ?? ""), `badge title ${shape.badgeTitle}`);
      const menu = await rowMenu(page, SHARED);
      const del = menu.find((item) => item.command === "project.delete");
      assert(del, `the shared row's menu has no project.delete: ${JSON.stringify(menu.map((item) => item.command))}`);
      assert(del.disabled === true, "a shared reference row offered an enabled Delete");
      assert(/read-only|shared reference/i.test(del.reason), `disabled reason ${del.reason}`);
      await clickMenuCommand(page, "project.delete");
      const opened = await dialogOpen(page);
      assert(opened === false, "clicking the disabled entry opened the delete window anyway");
      await dismissMenu(page);
      await capture(page, "01-shared-row-disabled");
      return { badge: shape.badge, disabled: del.disabled, reason: del.reason, dialog: opened };
    });

    await scenario("02", "the route refuses an administrator's delete of the shared row and the row survives", async () => {
      await reloadRegister(page);
      const before = await registerIds(page);
      const answer = await rest(page, "DELETE", `/api/projects/${SHARED}`);
      assert(answer.status === 403, `shared delete returned ${answer.status} ${answer.code}`);
      assert(answer.code === "PROJECT_SHARED_REFERENCE_READ_ONLY", `refusal code ${answer.code}`);
      assert(answer.deleted === null, `the refusal carried a deleted flag: ${JSON.stringify(answer)}`);
      await reloadRegister(page);
      const after = await registerIds(page);
      assert(after.join(",") === before.join(","), `the register changed after a refusal: ${JSON.stringify(after)}`);
      const shared = await rest(page, "GET", "/api/shared-projects");
      assert(shared.status === 200 && (shared.projects ?? []).includes(SHARED), `shared list after refusal ${JSON.stringify(shared)}`);
      const readable = await rest(page, "GET", `/api/projects/${SHARED}`);
      assert(readable.status === 200, `the refused project is no longer readable: ${readable.status} ${readable.code}`);
      await capture(page, "02-refused-and-surviving");
      return { status: answer.status, code: answer.code, rows: after.length, stillShared: true };
    });

    await scenario("03", "the same verb still deletes a row this session owns, so the refusal is about the registry", async () => {
      const created = await rest(page, "POST", "/api/projects", { project_id: CTRL, name: `ROW90 control ${CTRL}` });
      assert([200, 201].includes(created.status), `creating ${CTRL} returned ${created.status} ${created.code}`);
      await reloadRegister(page);
      assert((await registerIds(page)).includes(CTRL), "the control row never reached the register");
      const answer = await rest(page, "DELETE", `/api/projects/${CTRL}`);
      assert(answer.status === 200, `control delete returned ${answer.status} ${answer.code}`);
      assert(answer.deleted === true, `control delete carried no deleted flag: ${JSON.stringify(answer)}`);
      assert(answer.removed && Object.keys(answer.removed).length > 0, "the control delete reported an empty cascade");
      const gone = await rest(page, "GET", `/api/projects/${CTRL}`);
      assert(gone.status === 403, `the deleted control row reads back ${gone.status} ${gone.code}, not the 403 the route publishes`);
      await reloadRegister(page);
      const rows = await registerIds(page);
      assert(!rows.includes(CTRL), "the register still lists the deleted control row");
      await capture(page, "03-control-delete-succeeded");
      return { status: answer.status, removedTables: Object.keys(answer.removed).length, readBack: gone.status };
    });

    await scenario("04", "a session-less delete never reaches the shared gate", async () => {
      const answer = await rest(page, "DELETE", `/api/projects/${SHARED}`, null, { anonymous: true });
      assert(answer.status === 401, `anonymous shared delete returned ${answer.status} ${answer.code}`);
      assert(answer.code === "SESSION_REQUIRED", `session-less refusal code ${answer.code}`);
      const shared = await rest(page, "GET", "/api/shared-projects");
      assert((shared.projects ?? []).includes(SHARED), "the anonymous call removed the shared row from the list");
      return { status: answer.status, code: answer.code };
    });

    await scenario("05", "a viewer is stopped by the role policy, not by the read-only gate", async () => {
      await loginAs(page, VIEWER);
      await reloadRegister(page);
      assert((await registerIds(page)).includes(SHARED), "the shared row vanished for the viewer persona");
      const answer = await rest(page, "DELETE", `/api/projects/${SHARED}`);
      assert(answer.status === 403, `viewer shared delete returned ${answer.status} ${answer.code}`);
      assert(answer.code === "AUTHORIZATION_PERMISSION_DENIED", `viewer refusal code ${answer.code}`);
      const shape = await sharedRowShape(page, SHARED);
      assert(shape?.badge === "Shared", `the shared badge disappeared for a viewer: ${JSON.stringify(shape)}`);
      await loginAs(page, ADMIN);
      await reloadRegister(page);
      const survivor = await rest(page, "GET", `/api/projects/${SHARED}`);
      assert(survivor.status === 200, `${SHARED} did not survive the persona switch: ${survivor.status}`);
      await capture(page, "05-viewer-wall-first");
      return { status: answer.status, code: answer.code };
    });

    await scenario("06", "the refusal leaves no audit event, and the Persian register says the same reason", async () => {
      const audit = await rest(page, "GET", `/api/projects/${SHARED}/audit?limit=50`);
      assert(audit.status === 200, `the shared project's audit read returned ${audit.status} ${audit.code}`);
      const deletes = (audit.events ?? []).filter((action) => String(action).includes("project.delete"));
      assert(deletes.length === 0, `a refusal wrote delete events: ${JSON.stringify(audit.events)}`);
      await reloadRegister(page, "fa");
      assert((await registerIds(page)).includes(SHARED), "the Persian register lost the shared row");
      const menu = await rowMenu(page, SHARED);
      const del = menu.find((item) => item.command === "project.delete");
      assert(del?.disabled === true, `the Persian shared row's Delete is not disabled: ${JSON.stringify(del)}`);
      assert(/فقط‌خواندنی|اشتراکی/.test(del?.reason ?? ""), `Persian disabled reason ${del?.reason}`);
      assert(del?.label === "حذف", `Persian menu label ${del?.label}`);
      await dismissMenu(page);
      await capture(page, "06-persian-disabled-and-silent-audit");
      return { auditEvents: (audit.events ?? []).length, reason: del?.reason, label: del?.label };
    });

    await scenario("07", "the served Security Profiles dialog lists the Delete Projects box and applies none of it to the persona", async () => {
      await reloadRegister(page, "en");
      await openSecurityProfiles(page);
      await pickScope(page, "project");
      await pickProfile(page, HOLDER);
      const holder = await readBox(page);
      assert(holder.scope === "project", `the dialog is on ${holder.scope} scope after the switch`);
      assert(holder.selected === HOLDER, `${holder.selected} is the selected profile, not ${HOLDER}`);
      assert(holder.present, "the served Project Privileges list has no Delete Projects box at all");
      assert(holder.checked === true, `${HOLDER} no longer shows the box ticked: ${JSON.stringify(holder)}`);
      assert(holder.disabled === true, "a built-in profile's privilege box was editable in the served dialog");
      assert(/p\. 68/.test(holder.title), `the box's own title carries no p.68 citation: ${holder.title}`);
      assert(/delete projects/i.test(holder.label), `the box is labelled ${JSON.stringify(holder.label)}`);
      await pickProfile(page, PLAIN);
      const plain = await readBox(page);
      assert(plain.present && plain.checked === false, `${PLAIN} reads ${JSON.stringify(plain)}`);
      await pickScope(page, "global");
      const global = await readBox(page);
      assert(global.scope === "global", `the dialog is on ${global.scope} scope after the switch`);
      assert(global.present === false, "a project-scope box is served in the Global Privileges list too");
      const applied = await page.evaluate(
        `document.querySelector("[data-admin-security-applied]")?.textContent?.trim() ?? ""`,
      );
      assert(/Applied to your session: 0 privilege/i.test(applied), `applied notice reads ${JSON.stringify(applied)}`);
      const grant = await rest(page, "PUT", `${ADMIN_API}/users/preview-admin/profiles`, {
        scope: "project",
        profile_id: HOLDER,
        project_id: SEALED,
      });
      assert(grant.status === 404, `granting the box to the persona returned ${grant.status} ${grant.code}`);
      assert(grant.code === "USER_NOT_FOUND", `grant refusal code ${grant.code}`);
      const after = await rest(page, "GET", `${ADMIN_API}/security-profiles?scope=project`);
      assert(after.status === 200, `the profile list is unreadable after the refused grant: ${after.status}`);
      await capture(page, "07-served-box-unassigned");
      return {
        holderChecked: holder.checked,
        holderDisabled: holder.disabled,
        plainChecked: plain.checked,
        globalHasBox: global.present,
        applied,
        grantStatus: grant.status,
        grantCode: grant.code,
      };
    });

    report.sharedAudit = { events: scenarios.find((entry) => entry.id === "06")?.auditEvents ?? null };
    report.noiseAttribution = {
      apiFailures: attributeWitnessNoise(report, "apiFailures", [
        { scenario: "02", urlPath: `/api/projects/${SHARED}`, status: 403, reason: "the read-only gate refuses a shared reference delete" },
        { scenario: "03", urlPath: `/api/projects/${CTRL}`, status: 403, reason: "the deleted control row reads back refused, which is the product's answer for a project outside the caller's scope" },
        { scenario: "04", urlPath: `/api/projects/${SHARED}`, status: 401, reason: "a delete without a session never reaches the service" },
        { scenario: "05", urlPath: `/api/projects/${SHARED}`, status: 403, reason: "the coarse role policy answers before the read-only gate" },
        { scenario: "07", urlPath: `${ADMIN_API}/users/preview-admin/profiles`, status: 404, reason: "the signed-in persona is a demo identity with no directory row, so the served dialog cannot grant itself Chapter 8's box" },
      ]),
      exceptions: attributeWitnessNoise(report, "exceptions", []),
      consoleErrors: attributeWitnessNoise(report, "consoleErrors", []),
    };
    const unexplained = [report.apiFailures, report.exceptions, report.consoleErrors]
      .reduce((total, list) => total + (Array.isArray(list) ? list.length : 0), 0);
    assert(unexplained === 0, `unexplained noise: ${JSON.stringify({ apiFailures: report.apiFailures, exceptions: report.exceptions, consoleErrors: report.consoleErrors })}`);
  } finally {
    if (witness) await witness.stop();
    if (report) {
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
    }
    chrome.stop();
  }

  const failed = scenarios.filter((entry) => entry.status !== "pass");
  log(`\n${scenarios.length - failed.length}/${SCENARIO_IDS.length} scenarios passed`);
  for (const entry of failed) log(`FAILED ${entry.id}: ${String(entry.error ?? entry.name).split("\n")[0]}`);
  if (failed.length || scenarios.length !== SCENARIO_IDS.length) process.exitCode = 1;
}


main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
