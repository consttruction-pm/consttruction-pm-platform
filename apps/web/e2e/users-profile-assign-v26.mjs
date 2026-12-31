#!/usr/bin/env node
/**
 * Row 93 — the Users window's profile-assignment path, walked in Chromium.
 *
 * Chapter 8's assignment surface has been read but never driven. Row 92 walked the *profile definitions* dialog
 * and its Python witness assigned a profile to a minted account one layer below the page; the register booked
 * row 91's asymmetry (a preview persona has no directory row, so no served click can show a profile applied to
 * the signed-in session) — a claim the identity seed retired: the personas are directory rows now
 * (`src/construction_pm/preview/identity_accounts.py`), and scenario 01 of this walk reads that list off the
 * served panel, the signed-in account's form included. What row 91 withheld is still withheld here: this walk
 * writes only to accounts it mints, so applying a profile to the persona's own row stays an HTTP reading rather
 * than a clicked one. This harness is the half that lives in the served Users panel: the Add button, the
 * account list, the Global Profile select, the Resource Access modes, and the Project Access table with its
 * Assign panel and Remove buttons - each written by the client's own handlers, and each checked three ways: the
 * notice the panel paints, the row the panel re-renders, and the same store read back over the browser's own
 * session cookie.
 *
 * The panel is not a mock of the administration API. `createUser`, `updateUser`, `assignUserProfile`,
 * `setUserModules` and `deleteUser` (`apps/web/src/workspace-administration.ts:4249,4300,4348,4368,4392`) are
 * the only way this harness writes, and the assertions are on what the product does with them:
 *   - Add collects the password twice and the client refuses a bad draft before any request leaves (pp. 59, 73),
 *     so a scripted submit of a space-containing login name cannot reach the store at all;
 *   - an account created without a global profile is given the tenant default by the server (p. 61), which the
 *     re-rendered Global Profile select shows as `Default — …`;
 *   - the Project Access panel offers only OBS elements that hold no row yet, and it pre-selects a project
 *     profile the moment the access read resolves (`workspace-administration.ts:5575`), so the walk names the
 *     profile it wants before it presses an element (p. 59 step 5, p. 77);
 *   - an element assignment travels on `obs_id` alone, the row cites `p. 75`, and the tab's summary moves from
 *     p. 78's "no project access row" state to the p. 60 state - the served citations are server data, and this
 *     walk reads them rather than restating them;
 *   - Remove takes the row off and leaves the account (p. 75 step 4);
 *   - the Add route's superuser guard (p. 61: "Only an Admin Superuser can apply the Admin Superuser profile to
 *     a user") refuses the write, and the row that the refused write still left in the directory is listed by
 *     the panel - which is the finding `tests/test_users_profile_assign_v26.py` witnesses at the route.
 *
 * Nothing here reaches for a platform-owner session: the account the walk mints, assigns, and deletes belongs to
 * the served "Project administrator" persona, and every row this run creates is deleted by the last scenario.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/users-profile-assign-v26.mjs
 *
 * Boots its own full-stack preview through e2e/witness-boot.mjs and stops it first in the finally. Set
 * CUBI_PREVIEW_URL to attach to a preview you already serve.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "users-profile-assign-v26");
mkdirSync(outDir, { recursive: true });

const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07", "08", "09"];
const STAMP = Date.now().toString(36).toUpperCase();
const ADMIN = "Project administrator";
const SEALED = "preview-rps-01";
const ADMIN_API = `/api/projects/${SEALED}/administration`;
const USERS_API = `${ADMIN_API}/users`;
const SUPERUSER = "sp-global-admin-superuser";
const PROJECT_READ_ONLY = "sp-project-read-only";
const GLOBAL_DEFAULT = "sp-global-read-only";
const ENG = "CUBI-REF-001-OBS-ENG";
const CONST = "CUBI-REF-001-OBS-CONST";
const LOGIN = `row93.${STAMP.toLowerCase()}`;
const PERSONAL = `Row 93 ${STAMP}`;
const PASSWORD = "Row93Test1";  // a throwaway test password, never a real credential
const OBS_ELEMENT_COUNT = 24;

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const reads = [];
const writes = [];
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
  const file = `users-profile-assign-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/* ------------------------------------------------------------------ *
 * The seams this row needs
 * ------------------------------------------------------------------ */

/** One fetch from inside the served page, so the read carries the browser's own session cookie. */
async function rest(page, method, path, body = null) {
  const answer = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: ${body ? '{ "Content-Type": "application/json" }' : "{}"},
      body: ${body === null ? "undefined" : JSON.stringify(JSON.stringify(body))},
      credentials: "same-origin",
      redirect: "manual",
    });
    let json = null;
    try { json = await response.json(); } catch { json = null; }
    return {
      status: response.status,
      code: json?.code ?? null,
      details: json?.details ?? null,
      unassigned: json?.unassigned ?? null,
      user: json?.user ? {
        user_id: json.user.user_id, login_name: json.user.login_name,
        global_profile_id: json.user.global_profile_id ?? null,
        obs_project_profiles: json.user.obs_project_profiles ?? null,
        status: json.user.status, revision: json.user.revision,
      } : null,
      users: Array.isArray(json?.users) ? json.users.map((row) => ({
        user_id: row.user_id, login_name: row.login_name,
        global_profile_id: row.global_profile_id ?? null, protected: row.protected,
      })) : null,
      counts: json?.counts ?? null,
      // The route names the session's own account (administration_api.py:1748), which is what makes the panel's
      // self-delete guard a reading rather than a guess. v1 never needed it: an empty directory has no row of
      // the operator's to arm a button with.
      current_user_id: json?.current_user_id ?? null,
      can_edit_users: json?.can_edit_users ?? null,
      password_policy: json?.password_policy ?? null,
      rows: Array.isArray(json?.rows) ? json.rows : null,
      project_rows: Array.isArray(json?.project_rows) ? json.project_rows : null,
      elements_without_a_row: Array.isArray(json?.elements_without_a_row) ? json.elements_without_a_row : null,
      access: json?.access ?? null,
      deleted: json?.deleted ?? null,
    };
  })()`, { awaitPromise: true });
  (method === "GET" ? reads : writes).push({ scenario: current, method, path, status: answer.status, code: answer.code });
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

/** Administration > Users, in the served shell, ending on the account panel. */
async function openUsers(page, locale = "en") {
  await page.navigate(`${baseUrl}/app?view=live`, "form", "workspace reload");
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
  await sleep(900);
  await pinWorkspaceLanguage(page, locale);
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
      const item = document.querySelector('[data-desktop-command="admin.users"]');
      if (!item || item.disabled || !item.getClientRects().length) return false;
      item.click();
      return true;
    })()`);
    if (!clicked) await sleep(200);
  }
  assert(clicked, "Administration > Users is missing, hidden or disabled");
  await page.waitFor(
    'Boolean(document.querySelector("[data-administration-page] [data-admin-tab]"))',
    "the administration window's tabs",
    90000,
  );
  await page.click('[data-administration-page] [data-admin-tab="users"]');
  await page.waitFor(
    'document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab === "users"',
    "the Users tab to be the active one",
    60000,
  );
  await page.waitFor(
    'Boolean(document.querySelector("[data-admin-user-list]")) || Boolean(document.querySelector("[data-admin-users-error]"))',
    "the account list or its failure notice",
    30000,
  );
  const broken = await page.evaluate('document.querySelector("[data-admin-users-error]")?.textContent ?? ""');
  assert(!broken, `the served Users panel reports ${JSON.stringify(broken)}`);
  await sleep(400);
}

/** The whole panel as the operator sees it: list, filters, counts, and every editable half of the form. */
function readUsersPanel(page) {
  return page.evaluate(`(() => {
    const txt = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const form = document.querySelector("[data-admin-user-form]");
    const field = (named) => form?.querySelector('[name="' + named + '"]');
    const panel = document.querySelector("[data-admin-access-assign-panel]");
    // The three resource modes are plain radios named admin-user-resource-mode; the tab gives them no
    // data-attribute, so the checked one is found by name and read from its value.
    const mode = [...document.querySelectorAll('[name="admin-user-resource-mode"]')].find((row) => row.checked);
    return {
      list: [...document.querySelectorAll("[data-admin-user]")].map((row) => ({
        id: row.getAttribute("data-admin-user"), text: txt(row),
        current: row.getAttribute("aria-current") === "true",
      })),
      addDisabled: document.querySelector('[data-admin-action="new-user"]')?.disabled === true,
      cancel: Boolean(document.querySelector('[data-admin-action="cancel-user"]')),
      deleteId: document.querySelector("[data-admin-user-delete]")?.getAttribute("data-admin-user-delete") ?? null,
      deleteDisabled: document.querySelector("[data-admin-user-delete]")?.disabled === true,
      passwordDisabled: document.querySelector("[data-admin-user-password]")?.disabled === true,
      counts: [...document.querySelectorAll("[data-admin-user-count]")].map((row) => txt(row)),
      submitText: txt(form?.querySelector("button[type=submit]")),
      submitDisabled: form?.querySelector("button[type=submit]")?.disabled === true,
      meta: txt(document.querySelector("[data-admin-user-meta]")),
      protectedNotice: txt(document.querySelector("[data-admin-user-protected]")),
      loginValue: field("admin-user-login")?.value ?? null,
      loginReadonly: field("admin-user-login")?.hasAttribute("readonly") ?? null,
      loginDisabled: field("admin-user-login")?.disabled === null ? null : field("admin-user-login").disabled,
      nameValue: field("admin-user-name")?.value ?? null,
      profileValue: field("admin-user-profile")?.value ?? null,
      profileOptions: [...(field("admin-user-profile")?.options ?? [])].map((option) => ({
        value: option.value, text: txt(option), selected: option.selected,
      })),
      modules: [...document.querySelectorAll("[data-admin-user-module]")].map((box) => ({
        key: box.getAttribute("data-admin-user-module"), checked: box.checked, disabled: box.disabled,
      })),
      moduleCitations: [...document.querySelectorAll("[data-admin-user-module]")].map((box) =>
        txt(box.closest("label"))),
      resourceMode: mode?.value ?? null,
      resourceCount: txt(document.querySelector("[data-admin-resource-count]")),
      resourceNodes: [...document.querySelectorAll("[data-admin-user-node]")].map((box) => ({
        id: box.getAttribute("data-admin-user-node"), checked: box.checked,
      })),
      resourceTree: txt(document.querySelector("[data-admin-resource-tree]")).slice(0, 120),
      resourceSuperuser: txt(document.querySelector("[data-admin-resource-superuser]")),
      resourceOwner: txt(document.querySelector("[data-admin-resource-owner]")),
      nodesFieldValue: field("admin-user-nodes")?.value ?? null,
      accessSummary: txt(document.querySelector("[data-admin-access-summary]")),
      accessTable: Boolean(document.querySelector("[data-admin-access-table]")),
      accessOwner: txt(document.querySelector("[data-admin-access-owner]")),
      accessRows: [...document.querySelectorAll("[data-admin-access-row]")].map((row) => ({
        obsId: row.getAttribute("data-admin-access-row"), text: txt(row),
        page: txt(row.querySelector("td:nth-child(5)")),
        removable: [...row.querySelectorAll("[data-admin-access-remove]")].length,
      })),
      accessEmpty: txt(document.querySelector("[data-admin-access-table] tbody")),
      projectRowsNotice: txt(document.querySelector("[data-admin-access-project-rows]")),
      assignDisabled: document.querySelector("[data-admin-access-assign]")?.disabled === true,
      assignHint: txt(document.querySelector("[data-admin-access-hint]")),
      panelOpen: Boolean(panel),
      panelProfiles: [...(panel?.querySelector('[name="admin-project-access-profile"]')?.options ?? [])]
        .map((option) => ({ value: option.value, text: txt(option), selected: option.selected })),
      panelElements: [...(panel?.querySelectorAll("[data-admin-access-element]") ?? [])].map((button) => ({
        obsId: button.getAttribute("data-admin-access-element"), text: txt(button), disabled: button.disabled,
        title: button.getAttribute("title") ?? "",
      })),
      panelNotice: txt(panel?.querySelector(".cp-register-notice") ?? null),
      noticeState: document.querySelector("[data-admin-notice]")?.dataset.state ?? null,
      noticeText: txt(document.querySelector("[data-admin-notice]")),
    };
  })()`);
}

/** Type into a served field the way the panel's own change handler needs. */
async function setField(page, name, value) {
  const typed = await page.evaluate(`(() => {
    const input = document.querySelector('[data-admin-user-form] [name="${name}"]');
    if (!input || input.disabled || input.readOnly) return false;
    input.value = ${JSON.stringify(value)};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(typed, `${name} is missing, disabled or readonly in the served Users form`);
  await sleep(220);
}

/** Pick an option in one of the panel's selects, by value. */
async function pickOption(page, selector, value) {
  const picked = await page.evaluate(`(() => {
    const select = document.querySelector(${JSON.stringify(selector)});
    if (!select || select.disabled) return false;
    if (![...select.options].some((option) => option.value === ${JSON.stringify(value)})) return false;
    select.value = ${JSON.stringify(value)};
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(picked, `${selector} has no enabled option ${JSON.stringify(value)} in the served panel`);
  await sleep(300);
}

async function pressSubmit(page, label = "the Users form's submit") {
  const clicked = await page.evaluate(`(() => {
    const submit = document.querySelector('[data-admin-user-form] button[type=submit]');
    if (!submit || submit.disabled) return false;
    submit.click();
    return true;
  })()`);
  assert(clicked, `${label} was missing or disabled when the walk pressed it`);
  await sleep(1500);
}

/** The notice as it stands right now, so the next one can be told apart from it. */
function readNotice(page) {
  return page.evaluate(`(() => {
    const node = document.querySelector("[data-admin-notice]");
    return { state: node?.dataset?.state ?? null, text: (node?.textContent ?? "").replace(/\\s+/g, " ").trim() };
  })()`);
}

/**
 * Every repaint of the administration panel rewrites the host's children and the notice is one of them
 * (workspace-administration.ts renders it inside the same innerHTML assignment as the body). Counting those
 * repaints gives the walk a freshness clock: a scenario stamps the counter before it presses, and a notice
 * counts as its own only if the panel repainted since. Without the clock a repeated write whose sentence is
 * identical to the previous one - scenario 06's second assign - reads the stale notice and passes for free.
 */
async function startNoticeClock(page) {
  await page.waitFor(`(() => {
    if (window.__row93Notices !== undefined) return true;
    const host = document.querySelector("[data-admin-body]")?.parentElement;
    if (!host) return false;
    window.__row93Notices = 0;
    new MutationObserver(() => { window.__row93Notices += 1; }).observe(host, { childList: true });
    return true;
  })()`, "a repaint clock on the administration panel", 20000);
}

function noticeTick(page) {
  return page.evaluate("Number(window.__row93Notices ?? 0)");
}

/**
 * Wait for the notice this write painted. `effect` is a page-side expression naming what the write had to
 * change, so the walk never mistakes an in-flight repaint of the old state for the answer it asked for.
 */
async function waitNoticeWritten(page, state, pattern, tick, effect = "true") {
  await page.waitFor(
    `(() => {
      const node = document.querySelector("[data-admin-notice]");
      if (!node || node.dataset.state !== ${JSON.stringify(state)}) return false;
      const text = (node.textContent ?? "").replace(/\\s+/g, " ").trim();
      if (Number(window.__row93Notices ?? 0) <= ${tick}) return false;
      if (!(${effect})) return false;
      return new RegExp(${JSON.stringify(pattern)}, "i").test(text);
    })()`,
    `the ${state} notice matching ${pattern}`,
    40000,
  );
  const seen = await readNotice(page);
  writes.push({ scenario: current, state, pattern, text: seen.text });
  return seen.text;
}

async function clickControl(page, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const node = document.querySelector(${JSON.stringify(selector)});
    if (!node || node.disabled) return false;
    node.click();
    return true;
  })()`);
  assert(clicked, `${label} (${selector}) is missing or disabled in the served panel`);
  await sleep(900);
}

/* ------------------------------------------------------------------ *
 * The walk
 * ------------------------------------------------------------------ */

async function main() {
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  log(`witness: ${witness.runtime ? "booted" : "attached"} (preview ${baseUrl})`);

  const started = await (async () => {
    const chrome = await launchChrome();
    return { chrome };
  })();
  const chrome = started.chrome;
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

    const opening = await rest(page, "GET", USERS_API);
    assert(opening.status === 200, `the directory reads ${opening.status} ${opening.code}`);
    assert(opening.can_edit_users === true, "the signed-in administrator cannot edit users in this runtime");
    assert(opening.password_policy?.resource_node_max === 5, `the served node cap is ${opening.password_policy?.resource_node_max}`);

    // v2: the preview ships its demo personas as directory rows now, so every count below is taken against the
    // rows the run opened with instead of against an empty store. `rowTally(n)` is the panel's own row count once
    // this walk has created n accounts of its own; the seeded set is named, not waved through, and the final
    // cleanup asserts the directory is back to exactly that set — which is the stronger of the two claims, because
    // an empty-list expectation would have passed a walk that deleted a persona row along with its own.
    const seededLogins = (opening.users ?? []).map((row) => row.login_name);
    const rowTally = (extra) =>
      `document.querySelectorAll("[data-admin-user]").length === ${seededLogins.length + extra}`;
    assert(seededLogins.length > 0, `the served directory has no rows to walk against: ${JSON.stringify(opening.users)}`);

    report = {
      // v1 opened on an empty directory; v2 opens on the seeded persona rows. Same nine legs, same Assign/Remove
      // surface, same refused-Admin-Superuser finding — the counts moved, the protections did not.
      contract: "cubi-users-profile-assign-v26.v2",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      helpAuthority: {
        assignCommand: "G57530-01 p. 59 step 5 / p. 77 (Assign puts an OBS element on the account with a project profile)",
        removeCommand: "p. 75 step 4 (select the manager, then click Remove)",
        rowCitation: "p. 75 (the tab's own printed page, carried to the row as server data)",
        globalRule: "p. 61 (P6 Professional requires that all users have a global profile; only an Admin Superuser can apply the Admin Superuser profile)",
        noRowNeeded: "p. 78 (a user is not required to have a profile for every OBS element)",
        resources: "pp. 59, 79 (up to five resource nodes; an Admin Superuser is always granted All Resources)",
        superuserMaintenance: "p. 60 and G57535-02 p. 480 (only an Admin Superuser can add, edit or delete Admin Superusers)",
      },
      fixtures: {
        sealed: SEALED, login: LOGIN, personalName: PERSONAL, superuser: SUPERUSER,
        projectProfile: PROJECT_READ_ONLY, globalDefault: GLOBAL_DEFAULT,
        engineeringElement: ENG, constructionElement: CONST,
      },
      openingCounts: opening.counts,
      openingRows: (opening.users ?? []).map((row) => row.login_name),
      nodeCap: opening.password_policy?.resource_node_max ?? null,
      scenarios,
      screenshots,
      reads,
      writes,
      exceptions,
      consoleErrors,
      apiFailures,
    };

    await openUsers(page);
    await startNoticeClock(page);
    let mintedId = null;
    // The Count strips as scenario 01 found them, so scenario 03 can say what adding an account with no module
    // actually does to them: leaves them alone. v1 asserted ": 0" on both, which only an empty directory can show.
    let directoryCounts = null;

    await scenario("01", "the Users tab opens on the shipped directory with Add enabled", async () => {
      const panel = await readUsersPanel(page);
      // The persona rows are the served starting point: listed by the panel under their own ids, in the same set
      // the route answered, and with nothing of this walk's in them yet.
      assert(
        panel.list.length === seededLogins.length
        && [...seededLogins].sort().join(",") === panel.list.map((row) => row.id).sort().join(","),
        `the served directory is not the shipped persona set: ${JSON.stringify(panel.list.map((row) => row.id))} `
        + `against ${JSON.stringify(seededLogins)}`,
      );
      assert(panel.addDisabled === false, "the Add control is disabled for a session the directory says can edit users");
      // A directory that has rows in it does not open as a blank draft. `selectUserFromList` falls back to the
      // first listed account when nothing has been chosen yet (workspace-administration.ts:5771-5780), and the
      // render keeps that fallback when it paints the form (:6955), so the tab arrives filled with that row and
      // paints no create-mode Cancel. v1 read the same `cancel === false` as "starts in create mode"; with no
      // rows to select that was the only shape an empty store could take.
      assert(panel.cancel === false, "the panel opens a seeded directory as a fresh draft instead of on a listed row");
      const selected = panel.list.filter((row) => row.current);
      assert(selected.length === 1 && selected[0].id === panel.list[0]?.id,
        `the list paints ${selected.length} selected rows against ${panel.list.length}: ${JSON.stringify(panel.list)}`);
      const loginOf = (userId) => (opening.users ?? []).find((row) => row.user_id === userId)?.login_name ?? null;
      assert(panel.loginValue === loginOf(selected[0].id) && panel.loginReadonly === true,
        `the form opens on ${JSON.stringify([panel.loginValue, panel.loginReadonly])} for ${JSON.stringify(selected[0].id)}`);
      assert(panel.submitText === "Save user", `a stored row's form submits as ${JSON.stringify(panel.submitText)}`);
      // The Delete button is armed with the row the panel selected and is disabled exactly when that row is the
      // operator's own account — the shipped rule at workspace-administration.ts:7156 (`editable && selected &&
      // selected.userId !== view.currentUserId`). v1 could only claim the button was idle, because it had no
      // selection to arm it with.
      assert(panel.deleteId === selected[0].id,
        `the Delete button names ${JSON.stringify(panel.deleteId)} against the selected ${JSON.stringify(selected[0].id)}`);
      assert(panel.deleteDisabled === (selected[0].id === opening.current_user_id),
        `Delete is ${panel.deleteDisabled ? "disabled" : "enabled"} for ${JSON.stringify([selected[0].id, opening.current_user_id])}`);
      // The session's own row carries the "you" badge and no other row does, and no persona row is an owner row —
      // which is the route's own answer, not the panel's, because a badge-free list would prove nothing on its own.
      const youRows = panel.list.filter((row) => row.text.endsWith("you")).map((row) => row.id);
      assert(youRows.join(",") === opening.current_user_id,
        `the "you" badge is painted on ${JSON.stringify(youRows)} against the session's ${JSON.stringify(opening.current_user_id)}`);
      assert((opening.users ?? []).every((row) => row.protected === false)
        && panel.list.every((row) => row.text.includes("owner") === false),
        `an owner badge is painted for a persona the route says is unprotected: ${JSON.stringify(panel.list.map((row) => row.text))}`);
      assert(panel.protectedNotice === "", "the owner-protection notice is painted for a persona that is not an owner row");
      // With a row selected the access half is asked about that account, so it resolves to the p. 78 reading
      // instead of sitting on v1's empty-directory "Reading project access…".
      await page.waitFor(
        '(document.querySelector("[data-admin-access-summary]")?.textContent ?? "").indexOf("Reading project access") < 0',
        "the selected account's project access reading", 30000);
      const settled = await readUsersPanel(page);
      assert(settled.accessRows.length === 0, `the persona's account paints access rows before any assign: ${JSON.stringify(settled.accessRows)}`);
      assert(settled.accessSummary.includes("p. 78"), `the summary reads ${JSON.stringify(settled.accessSummary)}`);
      directoryCounts = panel.counts;
      await capture(page, "01-users-tab-opens-on-the-shipped-directory");
      return {
        listed: panel.list.length, addDisabled: panel.addDisabled, submitText: panel.submitText,
        counts: panel.counts, resourceMode: panel.resourceMode, accessSummary: settled.accessSummary.slice(0, 90),
        selectedRow: selected[0].id, selectedLogin: loginOf(selected[0].id), deleteArmed: panel.deleteId,
        deleteDisabled: panel.deleteDisabled, youBadge: youRows,
      };
    });

    await scenario("02", "a draft the client can see is wrong never reaches the server", async () => {
      await clickControl(page, '[data-admin-action="new-user"]', "the Add button");
      const draft = await readUsersPanel(page);
      assert(draft.cancel === true, "Add did not open a draft with a Cancel control");
      assert(draft.submitText === "Add user", `the draft's submit reads ${JSON.stringify(draft.submitText)}`);
      assert(draft.loginReadonly === false, "the draft's login name field is readonly");
      assert(draft.profileOptions.some((option) => option.value === ""), "the draft has no Default profile option");

      await setField(page, "admin-user-login", "row 93 spaces");
      const t1 = await noticeTick(page);
      await pressSubmit(page);
      const spaced = await waitNoticeWritten(page, "error", "login name is 1-255 characters", t1,
        rowTally(0));
      assert(spaced.includes("p. 59"), `the login-name refusal carries no citation: ${spaced}`);

      await setField(page, "admin-user-login", LOGIN);
      const t2 = await noticeTick(page);
      await pressSubmit(page);
      const missingName = await waitNoticeWritten(page, "error", "personal name", t2,
        rowTally(0));

      await setField(page, "admin-user-name", PERSONAL);
      await setField(page, "admin-user-password", "short");
      await setField(page, "admin-user-password-confirm", "short");
      const t3 = await noticeTick(page);
      await pressSubmit(page);
      const weak = await waitNoticeWritten(page, "error", "password", t3,
        rowTally(0));

      await setField(page, "admin-user-password", PASSWORD);
      await setField(page, "admin-user-password-confirm", `${PASSWORD}x`);
      const t4 = await noticeTick(page);
      await pressSubmit(page);
      const mismatch = await waitNoticeWritten(page, "error", "do not match", t4,
        rowTally(0));
      assert(mismatch.includes("p. 73"), `the confirmation refusal carries no citation: ${mismatch}`);

      // Four refused submits, no account: the directory is still the seeded set scenario 01 named, row for row.
      const after = await rest(page, "GET", USERS_API);
      assert([...seededLogins].sort().join(",") === (after.users ?? []).map((row) => row.login_name).sort().join(","),
        `the refused drafts changed the directory: ${JSON.stringify((after.users ?? []).map((row) => row.login_name))} against ${JSON.stringify(seededLogins)}`);
      await capture(page, "02-client-side-refusals-write-nothing");
      return { spaced, missingName, weak, mismatch, rowsAfterRefusals: (after.users ?? []).length,
        seededRows: seededLogins.length };
    });

    await scenario("03", "a completed draft is created by the panel and lands on the default global profile", async () => {
      await setField(page, "admin-user-password-confirm", PASSWORD);
      const tAdd = await noticeTick(page);
      await pressSubmit(page);
      const added = await waitNoticeWritten(page, "ok", "added", tAdd,
        rowTally(1));
      assert(added.includes(LOGIN), `the add notice reads ${JSON.stringify(added)}`);
      const stored = await rest(page, "GET", USERS_API);
      const row = (stored.users ?? []).find((item) => item.login_name === LOGIN) ?? null;
      assert(row, `the store does not list ${LOGIN}: ${JSON.stringify((stored.users ?? []).map((item) => item.login_name))}`);
      mintedId = row.user_id;
      assert(row.global_profile_id === GLOBAL_DEFAULT, `the minted account holds ${row.global_profile_id}, not the default`);

      const panel = await readUsersPanel(page);
      assert(panel.list.some((item) => item.id === mintedId && item.current), `the re-rendered list does not select the new row: ${JSON.stringify(panel.list)}`);
      assert(panel.loginValue === LOGIN && panel.nameValue === PERSONAL, `the form reads ${panel.loginValue}/${panel.nameValue}`);
      assert(panel.loginReadonly === true, "an existing account's login name is still editable");
      assert(panel.profileOptions.some((option) => option.value === SUPERUSER), "the Global Profile select hides the Admin Superuser row");
      assert(panel.profileValue === GLOBAL_DEFAULT || panel.profileValue === "",
        `the select reads ${JSON.stringify(panel.profileValue)} for a default-profile account`);
      assert(panel.meta.includes("Revision 1"), `the revision stamp reads ${JSON.stringify(panel.meta)}`);
      assert(panel.modules.length === 2, `the Module Access half lists ${panel.modules.length} boxes`);
      assert(panel.modules.every((box) => box.checked === false), `a fresh account holds module access: ${JSON.stringify(panel.modules)}`);
      assert(panel.counts.length === 2, `the count strip lists ${JSON.stringify(panel.counts)}`);
      // The account was added with no module ticked, so both strips keep the seeded holders named in scenario 01
      // and neither of them names this walk's login. v1 expected ": 0" on both lines, which is only what an empty
      // directory can show; the unchanged strips say more — the walk added a row without moving anyone's access.
      assert(panel.counts.join("|") === (directoryCounts ?? []).join("|"),
        `the minted account moved the Count strips: ${JSON.stringify(panel.counts)} against the opening ${JSON.stringify(directoryCounts)}`);
      assert(panel.counts.every((strip) => strip.includes(LOGIN) === false),
        `a Count strip names an account that holds no module: ${JSON.stringify(panel.counts)}`);
      await capture(page, "03-account-added-through-the-panel");
      return {
        notice: added, userId: mintedId, stored: row.global_profile_id, selectValue: panel.profileValue,
        revision: panel.meta, loginReadonly: panel.loginReadonly, counts: panel.counts,
      };
    });

    await scenario("04", "the Project Access half opens on p. 78's no-row state and Assign is offered", async () => {
      const panel = await readUsersPanel(page);
      assert(panel.accessTable === true, "the access table is missing for an editable account");
      assert(panel.accessOwner === "", "the D-44 owner exemption is painted for a minted account");
      assert(panel.accessEmpty.includes("p. 78") && /No project access row/i.test(panel.accessEmpty),
        `the empty table body reads ${JSON.stringify(panel.accessEmpty)}`);
      assert(panel.accessSummary.includes("p. 78"), `the summary reads ${JSON.stringify(panel.accessSummary)}`);
      assert(panel.accessRows.length === 0, `the account already holds rows: ${JSON.stringify(panel.accessRows)}`);
      assert(panel.assignDisabled === false, "Assign is disabled for a session that can edit users");
      assert(panel.assignHint.includes("p. 59, step 5"), `the hint reads ${JSON.stringify(panel.assignHint)}`);
      assert(panel.projectRowsNotice === "", "project-keyed rows were painted for an element-only account");
      await clickControl(page, "[data-admin-access-assign]", "the Assign button");
      const open = await readUsersPanel(page);
      assert(open.panelOpen === true, "Assign did not open its panel");
      assert(open.panelProfiles.length > 0, "the panel offers no project profile at all");
      assert(open.panelProfiles.every((option) => option.value !== ""), "the profile select carries an empty option");
      assert(open.panelElements.length === OBS_ELEMENT_COUNT, `the free-element list holds ${open.panelElements.length} buttons`);
      // Measured, not assumed: the panel does not wait for the operator to name a profile. When the access
      // read resolves it pre-selects the default project profile (workspace-administration.ts:5575), so every
      // element button is armed the moment Assign opens - one click and the row is written.
      const preselected = open.panelProfiles.filter((option) => option.selected);
      assert(preselected.length === 1, `${preselected.length} profile options arrive selected: ${JSON.stringify(open.panelProfiles)}`);
      assert(preselected[0].value !== "", "the panel pre-selects the empty option, so a click would assign nothing");
      assert(open.panelElements.every((button) => button.disabled === false),
        `${open.panelElements.filter((b) => b.disabled).length} element buttons are still disabled beside a selected profile`);
      assert(open.panelElements.every((button) => button.title.includes("p. 59, step 5")),
        `the element buttons carry no p. 59 citation: ${open.panelElements[0]?.title}`);
      await capture(page, "04-assign-panel-arms-its-default-profile");
      return {
        summary: open.accessSummary.slice(0, 120), emptyBody: open.accessEmpty.slice(0, 90),
        profiles: open.panelProfiles.length, elements: open.panelElements.length,
        hint: open.assignHint.slice(0, 90), preselectedProfile: preselected[0].value,
        preselectedText: preselected[0].text, armedWithoutChoosing: open.panelElements.filter((b) => !b.disabled).length,
      };
    });

    await scenario("05", "naming the profile in the select and clicking one element writes that one row", async () => {
      await pickOption(page, '[data-admin-access-assign-panel] [name="admin-project-access-profile"]', PROJECT_READ_ONLY);
      const armed = await readUsersPanel(page);
      assert(armed.panelProfiles.find((option) => option.selected)?.value === PROJECT_READ_ONLY,
        `the select reports ${JSON.stringify(armed.panelProfiles.filter((o) => o.selected))} after Read Only was chosen`);
      assert(armed.panelElements.length === OBS_ELEMENT_COUNT, `arming lost elements: ${armed.panelElements.length}`);
      assert(armed.panelElements.every((button) => button.disabled === false),
        `a profile was chosen and ${armed.panelElements.filter((b) => b.disabled).length} buttons stayed disabled`);
      const target = armed.panelElements.find((button) => button.obsId === ENG);
      assert(target && target.text.includes("Engineering Manager"), `the Engineering element is not offered: ${JSON.stringify(target)}`);
      const tAssign = await noticeTick(page);
      await clickControl(page, `[data-admin-access-element="${ENG}"]`, "the Engineering element button");
      const assigned = await waitNoticeWritten(page, "ok", "Project profile assigned", tAssign,
        'document.querySelectorAll("[data-admin-access-row]").length === 1');
      assert(assigned.includes("p. 77"), `the assign notice carries no citation: ${assigned}`);

      const panel = await readUsersPanel(page);
      assert(panel.panelOpen === false, "the Assign panel stayed open after the write");
      assert(panel.accessRows.length === 1, `the table lists ${panel.accessRows.length} rows after one assign`);
      const row = panel.accessRows[0];
      assert(row.obsId === ENG, `the written row is ${row.obsId}`);
      assert(row.text.includes("Engineering Manager"), `the row does not name its element: ${row.text}`);
      assert(row.text.includes("Read Only"), `the row does not name its profile: ${row.text}`);
      assert(row.page === "p. 75", `the row's own citation reads ${JSON.stringify(row.page)}`);
      assert(row.removable === 1, "the written row has no Remove button");
      assert(row.text.includes("—"), `the row paints a responsible manager where the seed has none: ${row.text}`);
      assert(panel.accessSummary.includes("p. 60"), `the summary still reads ${JSON.stringify(panel.accessSummary)}`);

      const stored = await rest(page, "GET", `${USERS_API}/${mintedId}/project-access`);
      assert(stored.status === 200 && stored.rows.length === 1, `the store answers ${stored.status} with ${stored.rows?.length} rows`);
      assert(stored.rows[0].obs_id === ENG && stored.rows[0].profile.profile_id === PROJECT_READ_ONLY, stored.rows[0]);
      assert(stored.rows[0].page === 75, `the store's row cites ${stored.rows[0].page}`);
      assert(stored.rows[0].governs_projects.length === 0, `the seed named projects under the element: ${JSON.stringify(stored.rows[0].governs_projects)}`);
      assert(stored.elements_without_a_row.length === OBS_ELEMENT_COUNT - 1, `the free list holds ${stored.elements_without_a_row.length} elements`);
      await capture(page, "05-element-row-written-and-read-back");
      return {
        notice: assigned, painted: row.text.slice(0, 140), citation: row.page,
        summary: panel.accessSummary.slice(0, 120), free: stored.elements_without_a_row.length,
        governs: stored.rows[0].governs_projects,
      };
    });

    await scenario("06", "a second element is its own row and Remove takes only the one selected", async () => {
      await clickControl(page, "[data-admin-access-assign]", "the Assign button a second time");
      const reopened = await readUsersPanel(page);
      assert(reopened.panelElements.length === OBS_ELEMENT_COUNT - 1,
        `the reopened panel offers ${reopened.panelElements.length} elements, not one fewer`);
      assert(reopened.panelElements.some((button) => button.obsId === ENG) === false,
        "the element that already holds a row is offered again");
      await pickOption(page, '[data-admin-access-assign-panel] [name="admin-project-access-profile"]', PROJECT_READ_ONLY);
      const tSecond = await noticeTick(page);
      await clickControl(page, `[data-admin-access-element="${CONST}"]`, "the Construction element button");
      await waitNoticeWritten(page, "ok", "Project profile assigned", tSecond,
        'document.querySelectorAll("[data-admin-access-row]").length === 2');
      const two = await readUsersPanel(page);
      assert(two.accessRows.length === 2, `the table lists ${two.accessRows.length} rows after two assigns`);
      // The store sorts element rows by obs_id, so the panel's order is alphabetical, not the assignment order.
      assert(two.accessRows.map((row) => row.obsId).join(",") === [CONST, ENG].join(","),
        `the rows are painted in ${JSON.stringify(two.accessRows.map((row) => row.obsId))}`);

      const tRemove = await noticeTick(page);
      await clickControl(page, `[data-admin-access-remove="${ENG}"]`, "the Engineering row's Remove button");
      const removed = await waitNoticeWritten(page, "ok", "was removed", tRemove,
        'document.querySelectorAll("[data-admin-access-row]").length === 1');
      assert(removed.includes("p. 75"), `the remove notice carries no citation: ${removed}`);
      const one = await readUsersPanel(page);
      assert(one.accessRows.length === 1 && one.accessRows[0].obsId === CONST,
        `the table holds ${JSON.stringify(one.accessRows.map((row) => row.obsId))} after one Remove`);
      const stored = await rest(page, "GET", `${USERS_API}/${mintedId}/project-access`);
      assert(stored.elements_without_a_row.length === OBS_ELEMENT_COUNT - 1,
        `the free list reads ${stored.elements_without_a_row.length} after the remove`);
      await capture(page, "06-two-rows-one-remove");
      return {
        notice: removed, afterFirst: two.accessRows.map((row) => row.obsId),
        afterRemove: one.accessRows.map((row) => row.obsId), free: stored.elements_without_a_row.length,
      };
    });

    await scenario("07", "the panel's own Remove takes the last row and the summary returns to p. 78", async () => {
      const tLast = await noticeTick(page);
      await clickControl(page, `[data-admin-access-remove="${CONST}"]`, "the last row's Remove button");
      const cleared = await waitNoticeWritten(page, "ok", "was removed", tLast,
        'document.querySelectorAll("[data-admin-access-row]").length === 0');
      assert(cleared.includes("p. 75"), `the last remove reads ${JSON.stringify(cleared)}`);
      const panel = await readUsersPanel(page);
      assert(panel.accessRows.length === 0, `rows survive the last remove: ${JSON.stringify(panel.accessRows.map((row) => row.obsId))}`);
      assert(panel.accessEmpty.includes("p. 78"), `the empty body reads ${JSON.stringify(panel.accessEmpty)}`);
      assert(panel.accessSummary.includes("p. 78"), `the summary reads ${JSON.stringify(panel.accessSummary)}`);
      const stored = await rest(page, "GET", `${USERS_API}/${mintedId}/project-access`);
      assert(stored.rows.length === 0 && stored.elements_without_a_row.length === OBS_ELEMENT_COUNT,
        `the store answers ${JSON.stringify({ rows: stored.rows?.length, free: stored.elements_without_a_row?.length })}`);
      assert(stored.access.mode === "no-project-profile" && stored.access.help_page === 78, stored.access);
      await capture(page, "07-last-row-removed");
      return { rows: panel.accessRows.length, free: stored.elements_without_a_row.length, access: stored.access };
    });

    await scenario("08", "an Add that asks for the Admin Superuser profile is refused and still leaves its row", async () => {
      await clickControl(page, '[data-admin-action="new-user"]', "the Add button");
      await setField(page, "admin-user-login", `${LOGIN}.su`);
      await setField(page, "admin-user-name", `${PERSONAL} SU`);
      await pickOption(page, '[data-admin-user-form] [name="admin-user-profile"]', SUPERUSER);
      await setField(page, "admin-user-password", PASSWORD);
      await setField(page, "admin-user-password-confirm", PASSWORD);
      const tSu = await noticeTick(page);
      await pressSubmit(page);
      const refusal = await waitNoticeWritten(page, "error", "Only an Admin Superuser can apply", tSu);
      assert(refusal.includes("p. 60") || refusal.includes("p. 61"), `the refusal carries no citation: ${refusal}`);

      // The guard fires after the identity row exists: the store lists an account the panel never finished
      // creating, and the panel only learns of it when the operator asks the window to read the directory again.
      const listed = await rest(page, "GET", USERS_API);
      const leftover = (listed.users ?? []).find((item) => item.login_name === `${LOGIN}.su`) ?? null;
      assert(leftover, "the refused Add wrote no row at all, so the panel's list is the whole story");
      assert(leftover.global_profile_id === null, `the leftover row holds ${JSON.stringify(leftover.global_profile_id)}`);
      const beforeRefresh = await readUsersPanel(page);
      const reloadSeen = beforeRefresh.list.some((item) => item.id === leftover.user_id);
      await clickControl(page, '[data-admin-action="reload"]', "the window's Refresh button");
      await page.waitFor(
        `Boolean(document.querySelector('[data-admin-user="${leftover.user_id}"]'))`,
        "the leftover row to appear once the directory is read again",
        30000,
      );
      const refreshed = await readUsersPanel(page);
      assert(refreshed.list.some((item) => item.id === leftover.user_id),
        `the panel does not list the leftover row: ${JSON.stringify(refreshed.list.map((item) => item.id))}`);

      // And the panel's own Delete is the way back out.
      await clickControl(page, `[data-admin-user="${leftover.user_id}"]`, "the leftover row");
      const armed = await readUsersPanel(page);
      assert(armed.deleteDisabled === false, "the leftover row's Delete button is disabled");
      assert(armed.profileValue === "" || armed.profileValue === GLOBAL_DEFAULT,
        `the select reads ${JSON.stringify(armed.profileValue)} for an account with no stored profile`);
      const tDelete = await noticeTick(page);
      await clickControl(page, `[data-admin-user-delete="${leftover.user_id}"]`, "the Delete button");
      const gone = await waitNoticeWritten(page, "ok", "removed", tDelete,
        rowTally(1));
      assert(gone.includes(`${LOGIN}.su`), `the delete notice reads ${JSON.stringify(gone)}`);
      const after = await rest(page, "GET", USERS_API);
      assert((after.users ?? []).some((item) => item.login_name === `${LOGIN}.su`) === false,
        "the leftover row survived the panel's own Delete");
      await capture(page, "08-superuser-add-refused-and-row-cleaned");
      return {
        refusal, leftoverId: leftover.user_id, leftoverProfile: leftover.global_profile_id,
        neededRefreshToList: !reloadSeen, selectShows: armed.profileValue, deleteNotice: gone,
        rowsAfterCleanup: (after.users ?? []).length,
      };
    });

    await scenario("09", "the resource halves cite pp. 59/79 and the panel's account is deleted again", async () => {
      await clickControl(page, `[data-admin-user="${mintedId}"]`, "the minted row");
      await pickOption(page, '[data-admin-user-form] [name="admin-user-state"]', "active");
      await page.evaluate(`(() => {
        const radio = document.querySelector('[name="admin-user-resource-mode"][value="selected"]');
        if (radio) { radio.click(); radio.dispatchEvent(new Event("change", { bubbles: true })); }
      })()`);
      await sleep(700);
      const opened = await readUsersPanel(page);
      assert(opened.resourceMode === "selected", `the resource mode radio did not take: ${JSON.stringify(opened.resourceMode)}`);
      assert(opened.resourceCount.includes("/ 5") && opened.resourceCount.includes("p. 59"),
        `the node counter reads ${JSON.stringify(opened.resourceCount)}`);
      assert(opened.resourceSuperuser === "", "the Admin Superuser resource notice is painted for a default-profile account");
      assert(opened.resourceOwner === "", "the D-44 owner notice is painted for a minted account");

      // Six nodes is refused by the client before any write, on the strength of the served cap alone.
      await setField(page, "admin-user-nodes", "R1, R2, R3, R4, R5, R6");
      const tCap = await noticeTick(page);
      await pressSubmit(page);
      const capped = await waitNoticeWritten(page, "error", "up to five resource nodes", tCap);
      assert(capped.includes("p. 59"), `the node refusal carries no citation: ${capped}`);
      const stillThere = await rest(page, "GET", USERS_API);
      const row = (stillThere.users ?? []).find((item) => item.user_id === mintedId) ?? null;
      assert(row && row.global_profile_id === GLOBAL_DEFAULT, `the refused save moved the account: ${JSON.stringify(row)}`);

      // p. 79's All Resources mode is a radio the panel repaints without a write.
      await page.evaluate(`(() => {
        const radio = document.querySelector('[name="admin-user-resource-mode"][value="all"]');
        if (radio) { radio.click(); radio.dispatchEvent(new Event("change", { bubbles: true })); }
      })()`);
      await sleep(600);
      const allMode = await readUsersPanel(page);
      assert(allMode.resourceMode === "all", `the All Resources radio did not take: ${JSON.stringify(allMode.resourceMode)}`);
      assert(allMode.resourceCount === "", "the five-node counter is still painted in All Resources mode");

      // Cleanup: the panel's own Delete, then the shipped directory exactly as the opening read named it.
      const tCleanup = await noticeTick(page);
      await clickControl(page, `[data-admin-user-delete="${mintedId}"]`, "the Delete button");
      const removed = await waitNoticeWritten(page, "ok", "removed", tCleanup,
        rowTally(0));
      assert(removed.includes(LOGIN), `the cleanup delete reads ${JSON.stringify(removed)}`);
      const final = await rest(page, "GET", USERS_API);
      // Both accounts this run created are gone and every persona row it opened with is still there. That is the
      // stricter cleanup claim, not the looser one: an expected-empty list cannot tell this walk's two rows from
      // the six it never touched, so it would have passed a run that deleted a persona along with its own account.
      assert([...seededLogins].sort().join(",") === (final.users ?? []).map((row2) => row2.login_name).sort().join(","),
        `cleanup left ${JSON.stringify((final.users ?? []).map((row2) => row2.login_name))} against the seeded ${JSON.stringify(seededLogins)}`);
      // The signed-in persona has a directory row after all. The identity seed put it there
      // (src/construction_pm/preview/identity_accounts.py), which retires the asymmetry rows 90-92 booked as
      // impossible; the route names the session's own id, so the claim is tied to the session rather than to a
      // literal this file chose. Unprotected is part of the reading: p. 60's Admin-Superuser guard has no served
      // target here, which is why the maintenance refusal still needs an owner-minted account.
      assert(final.current_user_id === opening.current_user_id
        && (final.users ?? []).some((row2) => row2.login_name === final.current_user_id && row2.protected === false),
        `the signed-in persona is not an unprotected directory row: ${JSON.stringify([final.current_user_id, (final.users ?? []).map((row2) => [row2.login_name, row2.protected])])}`);
      await capture(page, "09-resource-modes-and-cleanup");
      return {
        nodeCounter: opened.resourceCount, capped, resourceNodesPainted: opened.resourceNodes.length,
        resourceTree: opened.resourceTree, deleteNotice: removed, rowsLeft: (final.users ?? []).length,
        sessionRow: final.current_user_id, seededRows: seededLogins.length,
      };
    });

    report.mintedDuringRun = [LOGIN, `${LOGIN}.su`];
    report.noiseAttribution = {
      apiFailures: attributeWitnessNoise(report, "apiFailures", [
        {
          scenario: "08", urlPath: USERS_API, status: 403,
          reason: "the Add dialog was submitted with the built-in Admin Superuser profile, which p. 61 reserves to an Admin Superuser",
        },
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
