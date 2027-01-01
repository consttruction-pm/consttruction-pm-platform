#!/usr/bin/env node
/**
 * Row 94 — the Users window's Edit half, walked in Chromium.
 *
 * Row 93 walked this panel's *creation* half and its Project Access tab. What it left unread is the path an
 * operator takes every other day: select a stored account, change one part of it, press Save. That path is a
 * three-part write - `updateUser` PUTs the account (workspace-administration.ts:4279), `setUserModules` PUTs
 * `/modules` (:4327) and `assignUserProfile` PUTs `/profiles` (:4348) - and the panel decides *which* halves to
 * send by diffing its own draft against the row it read (workspace-administration.ts:9381-9406). Nothing had
 * witnessed that diff, the order, or what happens when one half fails alone.
 *
 * Help authority (G57530-01, chapter 8):
 *   - p. 59 "Choose Admin, Users" then the tabs: a login name is entered once, when the account is made, so the
 *     Edit dialog shows it and does not accept a new one (`admin-user-login` is rendered `readonly`, :6841);
 *   - p. 59 step 4 / p. 76: the Global Access tab holds the profile and the resource security, and "select up to
 *     five resource nodes" - the cap is the served `password_policy.resource_node_max`, read, not restated;
 *   - p. 60: "Only an Admin Superuser can add, edit, or delete Admin Superusers or change an Admin Superuser's
 *     password", and only an Admin Superuser may apply the Admin Superuser profile - which is what makes one
 *     Edit save a partial write: the account half lands and the profile half is refused alone;
 *   - pp. 60, 76: the dialog keeps the account, the module access and the profile as three separate objects,
 *     which is why one Save can move one of them and leave two;
 *   - p. 73: the Add dialog and the Password dialog both type the credential twice, so the panel's own mismatch
 *     refusal (":8007") has to fire before the request does;
 *   - p. 74: Count lists the users that hold access to each module - the strip under the account list is the
 *     visible answer to a module write.
 *
 * Every scenario ends at an effect the operator can see or a byte the store kept: the re-rendered form, the
 * Count strip, the notice the panel painted, and the same row read back over the browser's own session cookie.
 * The findings this walk books rather than smooths over: a Save always writes the account half even when the
 * draft is unchanged, which costs a revision; a refused profile write leaves the account changed and reports
 * the refusal as a bare code inside an otherwise-saved sentence; and a Save refused on its revision keeps the
 * account half it had already written, so the reload that says "the list was reloaded" re-seeds the draft
 * onto the refused writer's own value and the other writer's change is what disappears.
 *
 * Nothing here reaches for a platform-owner session. The account this walk mints, edits, re-passwords and
 * deletes belongs to the served "Project administrator" persona, and the last scenario leaves the directory
 * exactly as the opening read found it — which, since the identity seed projected the demo personas into the
 * store (`src/construction_pm/preview/identity_accounts.py`), means the shipped persona rows and nothing else.
 * Every count this walk asserts is therefore taken relative to the rows it opened with (`openingRows`, recorded
 * in the report): the walk still proves it adds exactly one row and removes exactly the row it added, and it now
 * proves that against a directory that has rows in it, which is the shape an operator actually meets.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/users-edit-save-v26.mjs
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
const outDir = join(artifactsDir, "users-edit-save-v26");
mkdirSync(outDir, { recursive: true });

const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07", "08", "09"];
const STAMP = Date.now().toString(36).toUpperCase();
const ADMIN = "Project administrator";
const SEALED = "preview-rps-01";
const ADMIN_API = `/api/projects/${SEALED}/administration`;
const USERS_API = `${ADMIN_API}/users`;
const SUPERUSER = "sp-global-admin-superuser";
const SUPERUSER_CODE = "SUPERUSER_PROFILE_REQUIRES_OWNER";
const GLOBAL_DEFAULT = "sp-global-read-only";
const OTHER_GLOBAL = "sp-resource-manager";
const LOGIN = `row94.${STAMP.toLowerCase()}`;
const PERSONAL = `Row 94 ${STAMP}`;
const RENAMED = `Row 94 edited ${STAMP}`;
const BACKSTAB = `Row 94 elsewhere ${STAMP}`;
const PASSWORD = "Row94Test1";  // a throwaway test password, never a real credential

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const reads = [];
const writes = [];
/* The panel's own writes, off the wire. `writes` can only see the requests this harness makes, so a Save the
 * product issued would be invisible in it - and the whole point of row 94 is which of the three halves
 * (`updateUser`, `/modules`, `/profiles`) a given Save actually reached. Every non-GET call under /api/ is
 * recorded here with its status; the harness's own probes are tagged out by the marker header below. */
const netWrites = [];
const inFlight = new Map();
// p. 76 step 3 is "Click Yes". Any modal the panel raises arrives here, so a delete that grows a
// confirmation is reported rather than left to stall the walk on an unhandled dialog.
const dialogs = [];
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
  const file = `users-edit-save-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/* ------------------------------------------------------------------ *
 * The seams this row needs
 * ------------------------------------------------------------------ */

/** One fetch from inside the served page, so the request carries the browser's own session cookie. */
async function rest(page, method, path, body = null) {
  const answer = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: ${body ? '{ "Content-Type": "application/json", "X-CUBI-Witness": "row94" }' : '{ "X-CUBI-Witness": "row94" }'},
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
      password_changed: json?.password_changed ?? null,
      module_access: json?.module_access ?? null,
      effective_privileges: Array.isArray(json?.effective_privileges) ? json.effective_privileges : null,
      user: json?.user ? {
        user_id: json.user.user_id, login_name: json.user.login_name,
        personal_name: json.user.personal_name, email: json.user.email, status: json.user.status,
        office_phone: json.user.office_phone, calendar_resource_id: json.user.calendar_resource_id,
        resource_all_access: json.user.resource_all_access,
        resource_nodes: Array.isArray(json.user.resource_nodes) ? json.user.resource_nodes : null,
        module_access: json.user.module_access ?? null,
        global_profile_id: json.user.global_profile_id ?? null,
        revision: json.user.revision, protected: json.user.protected,
      } : null,
      users: Array.isArray(json?.users) ? json.users.map((row) => ({
        user_id: row.user_id, login_name: row.login_name, personal_name: row.personal_name,
        office_phone: row.office_phone ?? null, email: row.email ?? null, status: row.status ?? null,
        global_profile_id: row.global_profile_id ?? null, module_access: row.module_access ?? null,
        resource_nodes: Array.isArray(row.resource_nodes) ? row.resource_nodes : null,
        resource_all_access: row.resource_all_access, revision: row.revision, protected: row.protected,
      })) : null,
      counts: json?.counts ?? null,
      can_edit_users: json?.can_edit_users ?? null,
      password_policy: json?.password_policy ?? null,
      deleted: json?.deleted ?? null,
    };
  })()`, { awaitPromise: true });
  (method === "GET" ? reads : writes).push({ scenario: current, method, path, status: answer.status, code: answer.code });
  return answer;
}

/** Everything this walk has sent to the store since `since`, harness probes included. */
function writesSince(since) {
  return writes.slice(since);
}

/** The requests the served page itself issued since `since` - the halves a Save fired. */
function netSince(since) {
  return netWrites.slice(since);
}

function wroteTo(since, suffix) {
  return netSince(since).filter((entry) => typeof entry.path === "string" && entry.path.endsWith(suffix));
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

/** The panel as the operator sees it, read from the Edit half's controls rather than from the draft. */
function readUsersPanel(page) {
  return page.evaluate(`(() => {
    const txt = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const form = document.querySelector("[data-admin-user-form]");
    const field = (named) => form?.querySelector('[name="' + named + '"]');
    const mode = [...document.querySelectorAll('[name="admin-user-resource-mode"]')].find((row) => row.checked);
    return {
      list: [...document.querySelectorAll("[data-admin-user]")].map((row) => ({
        id: row.getAttribute("data-admin-user"), text: txt(row),
        current: row.getAttribute("aria-current") === "true",
      })),
      submitText: txt(form?.querySelector("button[type=submit]")),
      submitDisabled: form?.querySelector("button[type=submit]")?.disabled === true,
      cancel: Boolean(document.querySelector('[data-admin-action="cancel-user"]')),
      meta: txt(document.querySelector("[data-admin-user-meta]")),
      protectedNotice: txt(document.querySelector("[data-admin-user-protected]")),
      deleteDisabled: document.querySelector("[data-admin-user-delete]")?.disabled === true,
      deleteId: document.querySelector("[data-admin-user-delete]")?.getAttribute("data-admin-user-delete") ?? null,
      passwordDisabled: document.querySelector("[data-admin-user-password]")?.disabled === true,
      passwordHeading: txt([...(form?.querySelectorAll("h4") ?? [])].find((h) => /Password/.test(h.textContent ?? ""))),
      counts: [...document.querySelectorAll("[data-admin-user-count]")].map((row) => ({
        key: row.getAttribute("data-admin-user-count"), text: txt(row),
      })),
      loginValue: field("admin-user-login")?.value ?? null,
      loginReadonly: field("admin-user-login")?.hasAttribute("readonly") ?? null,
      nameValue: field("admin-user-name")?.value ?? null,
      emailValue: field("admin-user-email")?.value ?? null,
      phoneValue: field("admin-user-phone")?.value ?? null,
      statusValue: field("admin-user-state")?.value ?? null,
      passwordValue: field("admin-user-password")?.value ?? null,
      passwordConfirmValue: field("admin-user-password-confirm")?.value ?? null,
      profileValue: field("admin-user-profile")?.value ?? null,
      profileText: (() => {
        const select = field("admin-user-profile");
        return select?.selectedOptions?.[0] ? txt(select.selectedOptions[0]) : null;
      })(),
      profileOptions: [...(field("admin-user-profile")?.options ?? [])].map((option) => ({
        value: option.value, text: txt(option), selected: option.selected,
      })),
      modules: [...document.querySelectorAll("[data-admin-user-module]")].map((box) => ({
        key: box.getAttribute("data-admin-user-module"), checked: box.checked, disabled: box.disabled,
      })),
      resourceMode: mode?.value ?? null,
      resourceCount: txt(document.querySelector("[data-admin-resource-count]")),
      resourceNodes: [...document.querySelectorAll("[data-admin-user-node]")].map((box) => ({
        id: box.getAttribute("data-admin-user-node"), checked: box.checked,
      })),
      nodesFieldValue: field("admin-user-nodes")?.value ?? null,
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

/** Tick or untick one Module Access checkbox through the panel's own change handler. */
async function toggleModule(page, key) {
  const flipped = await page.evaluate(`(() => {
    const box = document.querySelector('[data-admin-user-module="${key}"]');
    if (!box || box.disabled) return false;
    box.click();
    box.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(flipped, `the ${key} module checkbox is missing or disabled in the served panel`);
  await sleep(300);
}

/** Move the resource-security radio (p. 79's three modes) without pressing Save. */
async function pickResourceMode(page, mode) {
  const took = await page.evaluate(`(() => {
    const radio = document.querySelector('[name="admin-user-resource-mode"][value="${mode}"]');
    if (!radio || radio.disabled) return false;
    radio.click();
    radio.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(took, `the ${mode} resource-mode radio is missing or disabled in the served panel`);
  await sleep(600);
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

function readNotice(page) {
  return page.evaluate(`(() => {
    const node = document.querySelector("[data-admin-notice]");
    return { state: node?.dataset?.state ?? null, text: (node?.textContent ?? "").replace(/\\s+/g, " ").trim() };
  })()`);
}

/**
 * Every repaint of the administration panel rewrites the host's children and the notice is one of them, so the
 * walk keeps a repaint counter as a freshness clock: a scenario stamps the counter before it presses, and a
 * notice counts as its own only if the panel repainted since. Row 93 needed this for a repeated identical
 * sentence; this row needs it for the two saves that both answer `User saved.`
 */
async function startNoticeClock(page) {
  await page.waitFor(`(() => {
    if (window.__row94Notices !== undefined) return true;
    const host = document.querySelector("[data-admin-body]")?.parentElement;
    if (!host) return false;
    window.__row94Notices = 0;
    new MutationObserver(() => { window.__row94Notices += 1; }).observe(host, { childList: true });
    return true;
  })()`, "a repaint clock on the administration panel", 20000);
}

function noticeTick(page) {
  return page.evaluate("Number(window.__row94Notices ?? 0)");
}

/** Wait for the notice this write painted, with a page-side effect that must also hold. */
async function waitNoticeWritten(page, state, pattern, tick, effect = "true") {
  await page.waitFor(
    `(() => {
      const node = document.querySelector("[data-admin-notice]");
      if (!node || node.dataset.state !== ${JSON.stringify(state)}) return false;
      const text = (node.textContent ?? "").replace(/\\s+/g, " ").trim();
      if (Number(window.__row94Notices ?? 0) <= ${tick}) return false;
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

/** The stored row, read from the directory the browser is already entitled to. */
async function storedRow(page, userId) {
  const view = await rest(page, "GET", USERS_API);
  assert(view.status === 200, `the directory read answered ${view.status} ${view.code}`);
  return (view.users ?? []).find((row) => row.user_id === userId) ?? null;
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
  await page.cdp.send("Page.enable", {});
  page.cdp.on("Page.javascriptDialogOpening", (params) => {
    dialogs.push({ scenario: current, type: params.type ?? "", message: params.message ?? "" });
  });
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push({ scenario: current, text: params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception" });
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push({ scenario: current, text: (params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" ") });
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const request = params.request ?? {};
    const url = request.url ?? "";
    if (!url.includes("/api/")) return;
    const headers = request.headers ?? {};
    const tagged = Object.keys(headers).some((name) => name.toLowerCase() === "x-cubi-witness");
    inFlight.set(params.requestId, {
      method: request.method ?? "?",
      path: url.replace(baseUrl, "").split("?")[0],
      query: url.split("?")[1] ?? "",
      scenario: current,
      witness: tagged,
    });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    const seen = inFlight.get(params.requestId);
    if (seen && seen.method !== "GET" && seen.method !== "HEAD" && !seen.witness) {
      netWrites.push({ ...seen, status: params.response?.status ?? 0 });
      if ((params.response?.status ?? 0) < 300 || (params.response?.status ?? 0) >= 400) inFlight.delete(params.requestId);
    }
    if (!url.includes("/api/")) return;
    const status = params.response?.status ?? 0;
    if (status < 400) return;
    apiFailures.push({ scenario: current, status, url: url.replace(baseUrl, "").split("?")[0] });
  });
  page.cdp.on("Network.loadingFailed", (params) => {
    inFlight.delete(params.requestId);
  });

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
    await loginAs(page, ADMIN);

    const opening = await rest(page, "GET", USERS_API);
    assert(opening.status === 200, `the directory reads ${opening.status} ${opening.code}`);
    assert(opening.can_edit_users === true, "the signed-in administrator cannot edit users in this runtime");
    assert(opening.password_policy?.resource_node_max === 5, `the served node cap is ${opening.password_policy?.resource_node_max}`);

    // v2: the served directory is no longer empty. The preview projects its demo personas into the identity
    // store (src/construction_pm/preview/identity_accounts.py), so the shipped rows are the baseline this walk
    // measures against. `rowTally(n)` is the DOM's own count of directory rows plus the n rows this walk has
    // created, and `seededLogins` is the set read over the route before any click: the walk's protections are
    // unchanged — it still ends with its own account deleted — but "deleted" now means "back to the seeded set",
    // which is the stronger claim of the two because it names the rows that must survive.
    const seededLogins = (opening.users ?? []).map((row) => row.login_name);
    const rowTally = (extra) =>
      `document.querySelectorAll("[data-admin-user]").length === ${seededLogins.length + extra}`;
    assert(seededLogins.length > 0, `the served directory has no rows to walk against: ${JSON.stringify(opening.users)}`);

    report = {
      // v1 opened on an empty directory; v2 opens on the seeded persona rows and states every count
      // relative to them. Same nine legs, same three-part write, same partial-write findings.
      contract: "cubi-users-edit-save-v26.v2",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      helpAuthority: {
        editPath: "G57530-01 p. 59 (Choose Admin, Users, then the tabs) — the tabs are separate objects, so a Save can write one and skip two",
        loginImmutable: "p. 59 step 3 (the login name is entered when the user is added); the Edit dialog shows it readonly (workspace-administration.ts:6841)",
        threePartWrite: "pp. 60, 76 (module access and the global profile are their own tabs, written by /modules and /profiles)",
        superuserRule: "p. 60 (only an Admin Superuser can apply the Admin Superuser profile, or change one's password)",
        countStrip: "p. 74 (Count lists the users that hold access to each module)",
        confirmTwice: "p. 73 with G57535-02 pp. 493, 495 (the credential is typed twice; a mismatch is named before any request)",
        resourceCap: "pp. 59, 79 (up to five resource nodes; No Resources clears the list, All Resources ignores it)",
      },
      fixtures: {
        sealed: SEALED, login: LOGIN, personalName: PERSONAL, edited: RENAMED, elsewhere: BACKSTAB,
        superuser: SUPERUSER, globalDefault: GLOBAL_DEFAULT, passwordLength: PASSWORD.length,
      },
      openingCounts: opening.counts,
      openingRows: (opening.users ?? []).map((row) => row.login_name),
      nodeCap: opening.password_policy?.resource_node_max ?? null,
      policyEnabled: opening.password_policy?.enabled ?? null,
      scenarios,
      screenshots,
      reads,
      writes,
      netWrites,
      dialogs,
      exceptions,
      consoleErrors,
      apiFailures,
    };

    await openUsers(page);
    await startNoticeClock(page);
    let mintedId = null;

    await scenario("01", "the panel mints the row this walk edits, then opens it with the login name locked", async () => {
      const before = await readUsersPanel(page);
      // The shipped directory, read off the panel rather than trusted from the store: exactly the persona rows,
      // each listed under its own id, and none of them the account this walk is about to create. An empty
      // list here would mean the identity seed did not reach the served page, which is the gap this re-walk
      // exists to close; a longer one would mean the walk is not the only writer.
      assert(
        before.list.length === seededLogins.length
        && [...seededLogins].sort().join(",") === before.list.map((row) => row.id).sort().join(","),
        `the served directory is not the shipped persona set: ${JSON.stringify(before.list.map((row) => row.id))} `
        + `against ${JSON.stringify(seededLogins)}`,
      );
      // The panel's list rows carry no protection flag, so the claim is read off the route the page itself
      // answered: not one shipped persona holds the Admin Superuser profile, which is what keeps this walk's
      // Delete of its own account a USER_DELETE_SELF refusal (409) rather than a protected-row guard (the
      // register's leg 14), and what makes the seeded rows deletable targets for an administrator in general.
      assert((opening.users ?? []).length === seededLogins.length
        && (opening.users ?? []).every((row) => row.protected === false),
        `the seeded directory answers a protection flag: ${JSON.stringify((opening.users ?? []).map((row) => [row.login_name, row.protected]))}`);
      await clickControl(page, '[data-admin-action="new-user"]', "the Add button");
      await setField(page, "admin-user-login", LOGIN);
      await setField(page, "admin-user-name", PERSONAL);
      await setField(page, "admin-user-password", PASSWORD);
      await setField(page, "admin-user-password-confirm", PASSWORD);
      await setField(page, "admin-user-email", `${LOGIN}@example.test`);
      await setField(page, "admin-user-phone", "0000");
      const tAdd = await noticeTick(page);
      await pressSubmit(page);
      const added = await waitNoticeWritten(page, "ok", "added", tAdd, rowTally(1));
      assert(added.includes(LOGIN), `the add notice reads ${JSON.stringify(added)}`);
      const view = await rest(page, "GET", USERS_API);
      const minted = (view.users ?? []).find((item) => item.login_name === LOGIN) ?? null;
      assert(minted, `the store does not list ${LOGIN}`);
      assert(minted.global_profile_id === GLOBAL_DEFAULT, `the fresh account holds ${minted.global_profile_id}, not the tenant default (p. 61)`);
      mintedId = minted.user_id;

      // Now the Edit half opens on that row without any Add control being pressed a second time.
      const panel = await readUsersPanel(page);
      assert(panel.list.some((item) => item.id === mintedId && item.current),
        `the re-rendered list does not select the new row: ${JSON.stringify(panel.list)}`);
      assert(panel.loginReadonly === true, "the Edit dialog lets the login name be retyped (p. 59)");
      assert(panel.loginValue === LOGIN && panel.nameValue === PERSONAL, `the form reads ${panel.loginValue}/${panel.nameValue}`);
      assert(panel.submitText === "Save user", `the submit button reads ${JSON.stringify(panel.submitText)}`);
      assert(panel.cancel === false, "the Edit dialog paints the create-mode Cancel control");
      assert(panel.meta.includes("Revision 1"), `the revision stamp reads ${JSON.stringify(panel.meta)}`);
      assert(panel.deleteDisabled === false, "Delete is disabled for a stored row the persona can manage");
      assert(panel.passwordDisabled === false, "Password is disabled for a stored row");
      assert(panel.protectedNotice === "", "the owner-protection notice is painted for a minted account");
      assert(panel.modules.length === 2 && panel.modules.every((box) => box.checked === false),
        `a fresh account opens with module access: ${JSON.stringify(panel.modules)}`);
      assert(panel.emailValue === `${LOGIN}@example.test`, `the Contact half reads ${JSON.stringify(panel.emailValue)}`);
      assert(panel.passwordHeading.includes("Change Password"), `the password half is headed ${JSON.stringify(panel.passwordHeading)}`);
      assert(panel.resourceMode === "none", `a fresh account opens in ${JSON.stringify(panel.resourceMode)} resource mode`);
      await capture(page, "01-minted-row-opens-locked");
      return {
        addNotice: added, userId: mintedId, revision: panel.meta, loginReadonly: panel.loginReadonly,
        submitText: panel.submitText, passwordHeading: panel.passwordHeading, resourceMode: panel.resourceMode,
        counts: panel.counts.map((entry) => entry.text),
      };
    });

    await scenario("02", "one edited General field writes the account and moves its revision", async () => {
      const tSave = await noticeTick(page);
      const wBase = netWrites.length;
      await setField(page, "admin-user-name", RENAMED);
      await setField(page, "admin-user-phone", "1234");
      await pressSubmit(page);
      const saved = await waitNoticeWritten(page, "ok", "User saved", tSave,
        'Boolean(document.querySelector("[data-admin-user]"))');
      const accountWrites = wroteTo(wBase, `/${mintedId}`);
      assert(accountWrites.length === 1 && accountWrites[0].status === 200,
        `the account half wrote ${JSON.stringify(accountWrites)}`);
      assert(wroteTo(wBase, "/modules").length === 0, "an untouched Module Access tab still wrote /modules");
      assert(wroteTo(wBase, "/profiles").length === 0, "an untouched Global Access tab still wrote /profiles");
      const row = await storedRow(page, mintedId);
      assert(row.personal_name === RENAMED, `the store kept ${JSON.stringify(row.personal_name)}`);
      assert(row.office_phone === "1234", `the store kept office_phone ${JSON.stringify(row.office_phone)}`);
      assert(row.login_name === LOGIN, "the account's login name moved with the edit");
      assert(row.revision === 2, `the revision after one edit is ${row.revision}`);
      const panel = await readUsersPanel(page);
      assert(panel.nameValue === RENAMED, `the re-rendered form reads ${JSON.stringify(panel.nameValue)}`);
      assert(panel.meta.includes("Revision 2"), `the revision stamp reads ${JSON.stringify(panel.meta)}`);
      assert(panel.list.some((item) => item.id === mintedId && item.text.includes(RENAMED)),
        `the list still shows the old name: ${JSON.stringify(panel.list)}`);
      await capture(page, "02-general-edit-writes-account");
      return {
        saved, accountWrites: accountWrites.length, subWrites: netSince(wBase).length,
        storedName: row.personal_name, storedPhone: row.office_phone, revision: row.revision,
        listText: panel.list.map((item) => item.text),
      };
    });

    await scenario("03", "a Save with nothing changed still writes the account half and costs a revision", async () => {
      const tSave = await noticeTick(page);
      const wBase = netWrites.length;
      await pressSubmit(page);
      const saved = await waitNoticeWritten(page, "ok", "User saved", tSave, "true");
      const accountWrites = wroteTo(wBase, `/${mintedId}`);
      assert(accountWrites.length === 1 && accountWrites[0].status === 200,
        `an untouched Save wrote ${JSON.stringify(accountWrites)}`);
      assert(netSince(wBase).filter((entry) => /\/(modules|profiles|password)$/.test(entry.path)).length === 0,
        `an untouched Save reached a subroute: ${JSON.stringify(netSince(wBase))}`);
      const row = await storedRow(page, mintedId);
      assert(row.revision === 3, `an untouched Save left the revision at ${row.revision}`);
      assert(row.personal_name === RENAMED && row.global_profile_id === GLOBAL_DEFAULT,
        `the untouched Save moved a stored field: ${JSON.stringify(row)}`);
      // USER_NO_UPDATES is the store's rule for an empty payload (user_directory.py:977); the panel always
      // sends the whole account object, so this branch is unreachable from the served dialog and only the
      // Python witness can say what it answers.
      await capture(page, "03-unchanged-save-costs-a-revision");
      return { saved, writes: netSince(wBase).length, revision: row.revision, profile: row.global_profile_id };
    });

    await scenario("04", "a module checkbox is its own write and the Count strip names the account", async () => {
      const keys = (await readUsersPanel(page)).modules.map((box) => box.key);
      assert(keys.length === 2, `the panel lists ${JSON.stringify(keys)} module boxes`);
      const key = keys[0];
      const tSave = await noticeTick(page);
      const wBase = netWrites.length;
      await toggleModule(page, key);
      await pressSubmit(page);
      const saved = await waitNoticeWritten(page, "ok", "User saved", tSave, "true");
      const moduleWrites = wroteTo(wBase, "/modules");
      assert(moduleWrites.length === 1 && moduleWrites[0].status === 200,
        `the module half wrote ${JSON.stringify(moduleWrites)}`);
      assert(wroteTo(wBase, "/profiles").length === 0, "a module-only Save still wrote /profiles");
      const row = await storedRow(page, mintedId);
      assert(row.module_access?.[key] === true, `the store reports ${JSON.stringify(row.module_access)}`);
      const panel = await readUsersPanel(page);
      const strip = panel.counts.find((entry) => entry.key === key);
      // p. 74: Count lists the users that hold access to each module. The strip's job is the whole directory,
      // not this walk's row, so the pin is the seeded holder set plus the one account that was just granted —
      // read from the route the run opened with, so the number is measured rather than restated.
      const seededHolders = (opening.counts?.[key]?.login_names) ?? [];
      assert(strip && strip.text.includes(`: ${seededHolders.length + 1}`) && strip.text.includes(LOGIN)
        && seededHolders.every((login) => strip.text.includes(login)),
        `the Count strip reads ${JSON.stringify(strip)} against the seeded holders ${JSON.stringify(seededHolders)}: ${JSON.stringify(panel.counts)}`);
      assert(panel.meta.includes("Revision 4"), `the account half was written too, and revision reads ${JSON.stringify(panel.meta)}`);
      const direct = await rest(page, "GET", `${USERS_API}?module=${key}`);
      assert((direct.users ?? []).some((item) => item.user_id === mintedId),
        "the served module filter does not list the account the Count strip counts");
      await capture(page, "04-module-write-and-count");
      return {
        saved, moduleKey: key, writes: netSince(wBase).map((entry) => `${entry.method} ${entry.path.split("/").pop()} ${entry.status}`),
        stored: row.module_access, countStrip: strip.text, revision: row.revision, filtered: (direct.users ?? []).length,
      };
    });

    await scenario("05", "the profile select is a third write, and an unchanged select writes nothing", async () => {
      const panel = await readUsersPanel(page);
      assert(panel.profileOptions.some((option) => option.value === OTHER_GLOBAL),
        `the Edit select offers ${JSON.stringify(panel.profileOptions.map((option) => option.value))}, not ${OTHER_GLOBAL}`);
      assert(panel.profileValue === GLOBAL_DEFAULT, `the select opens on ${JSON.stringify(panel.profileValue)}`);
      const tSave = await noticeTick(page);
      const wBase = netWrites.length;
      await pickOption(page, '[data-admin-user-form] [name="admin-user-profile"]', OTHER_GLOBAL);
      await pressSubmit(page);
      const saved = await waitNoticeWritten(page, "ok", "User saved", tSave, "true");
      const profileWrites = wroteTo(wBase, "/profiles");
      assert(profileWrites.length === 1 && profileWrites[0].status === 200,
        `the profile half wrote ${JSON.stringify(profileWrites)}`);
      assert(wroteTo(wBase, "/modules").length === 0, "a profile-only Save reached /modules");
      const row = await storedRow(page, mintedId);
      assert(row.global_profile_id === OTHER_GLOBAL, `the store holds ${row.global_profile_id}, not ${OTHER_GLOBAL}`);
      const effective = await rest(page, "PUT", `${USERS_API}/${mintedId}/profiles`, {
        scope: "global", profile_id: OTHER_GLOBAL, project_id: "", obs_id: "", remove: false,
      });
      assert(effective.status === 200 && (effective.effective_privileges ?? []).length > 0,
        `the same assignment repeated answers ${effective.status} ${effective.code} with ${JSON.stringify(effective.effective_privileges)}`);
      // Pressing Save again with the same select must not write the profile half a second time.
      const tAgain = await noticeTick(page);
      const wAgain = netWrites.length;
      await pressSubmit(page);
      await waitNoticeWritten(page, "ok", "User saved", tAgain, "true");
      assert(wroteTo(wAgain, "/profiles").length === 0,
        `an unchanged profile was written a second time: ${JSON.stringify(netSince(wAgain))}`);
      assert(wroteTo(wAgain, "/modules").length === 0, "an unchanged module set was written a second time");
      const after = await readUsersPanel(page);
      assert(after.profileValue === OTHER_GLOBAL, `the select reads back ${JSON.stringify(after.profileValue)}`);
      // The skipped profile half does not stop the account half: the unchanged Select is its own
      // revision, which is why this figure is read after the second Save rather than the first.
      const afterRow = await storedRow(page, mintedId);
      assert(afterRow.revision === row.revision + 1,
        `the second Save left the revision at ${afterRow.revision}, not ${row.revision + 1}`);
      await capture(page, "05-profile-write-and-skip");
      return {
        saved, chosen: OTHER_GLOBAL, profileWrites: profileWrites.length,
        effectivePrivileges: (effective.effective_privileges ?? []).length,
        secondSaveWrites: netSince(wAgain).map((entry) => entry.path.split("/").pop()),
        stored: row.global_profile_id, selectText: after.profileText,
        revisionAfterFirstSave: row.revision, revisionAfterSecondSave: afterRow.revision,
      };
    });

    await scenario("06", "the p. 60 guard splits one Save in two: the account lands, the profile is refused", async () => {
      const before = await storedRow(page, mintedId);
      const tSave = await noticeTick(page);
      const wBase = netWrites.length;
      await pickOption(page, '[data-admin-user-form] [name="admin-user-profile"]', SUPERUSER);
      await pressSubmit(page);
      const partial = await waitNoticeWritten(page, "ok", "Account saved, but", tSave,
        `document.querySelector('[name="admin-user-profile"]')?.value !== ${JSON.stringify(SUPERUSER)}`);

      const accountWrites = wroteTo(wBase, `/${mintedId}`);
      const profileWrites = wroteTo(wBase, "/profiles");
      assert(accountWrites.length === 1 && accountWrites[0].status === 200,
        `the account half did not land: ${JSON.stringify(accountWrites)}`);
      assert(profileWrites.length === 1 && profileWrites[0].status === 403,
        `the profile half answered ${JSON.stringify(profileWrites)}`);
      assert(partial.includes(SUPERUSER_CODE),
        `the partial sentence does not name ${SUPERUSER_CODE}: ${JSON.stringify(partial)}`);
      const row = await storedRow(page, mintedId);
      assert(row.global_profile_id !== SUPERUSER, "the refused write applied the Admin Superuser profile anyway");
      // The half that was refused never spent a revision; the half that landed spent exactly one.
      assert(row.revision === before.revision + 1,
        `the split Save moved the revision ${before.revision} -> ${row.revision}`);
      const panel = await readUsersPanel(page);
      assert(panel.profileValue === row.global_profile_id,
        `the select shows ${JSON.stringify(panel.profileValue)} while the store holds ${row.global_profile_id}`);
      await capture(page, "06-profile-half-refused-alone");
      return {
        partial, namedCode: SUPERUSER_CODE, accountWrites: accountWrites.length,
        profileStatus: profileWrites[0].status, profileCode: SUPERUSER_CODE,
        storedProfile: row.global_profile_id, selectValue: panel.profileValue,
        revisionBefore: before.revision, revisionAfter: row.revision,
      };
    });

    await scenario("07", "a stale Save is refused by name, yet its account half has already landed", async () => {
      const stale = await readUsersPanel(page);
      const revision = Number((stale.meta.match(/Revision (\d+)/) ?? [])[1]);
      assert(Number.isInteger(revision), `the revision stamp is unreadable: ${JSON.stringify(stale.meta)}`);
      const TYPED = `${RENAMED} (typed twice)`;
      // Type a change into the draft only.
      await setField(page, "admin-user-name", TYPED);
      // Then let another writer take the row through the same route, with the revision this draft holds.
      const elsewhere = await rest(page, "PUT", `${USERS_API}/${mintedId}`, {
        expected_revision: revision, personal_name: BACKSTAB,
      });
      assert(elsewhere.status === 200, `the behind-the-back write answered ${elsewhere.status} ${elsewhere.code}`);
      assert(elsewhere.user.revision === revision + 1, `the store moved the revision to ${elsewhere.user.revision}`);
      const tSave = await noticeTick(page);
      const wBase = netWrites.length;
      await pressSubmit(page);
      const conflict = await waitNoticeWritten(page, "error", "saved this account first", tSave,
        `document.querySelector('[name="admin-user-name"]')?.value === ${JSON.stringify(TYPED)}`);
      assert(conflict.includes("reloaded"), `the refusal does not say what the panel did: ${JSON.stringify(conflict)}`);
      const rejected = wroteTo(wBase, `/${mintedId}`);
      assert(rejected.length === 1 && rejected[0].status === 409,
        `the stale Save answered ${JSON.stringify(rejected)}`);
      // The wire gives the status; the code the panel's sentence paraphrases is read off the same route with the
      // same stale revision. That probe is tagged out of netWrites, so the 409 above stays the write counted.
      const probe = await rest(page, "PUT", `${USERS_API}/${mintedId}`, {
        expected_revision: revision, office_phone: "9999",
      });
      assert(probe.status === 409 && probe.code === "USER_REVISION_CONFLICT",
        `the same stale revision answered ${probe.status} ${probe.code}`);
      assert((await storedRow(page, mintedId)).office_phone !== "9999",
        "the refused extras write landed anyway");
      const afterReload = await readUsersPanel(page);
      assert(afterReload.cancel === false, "the reload left the panel in create mode");
      // The store's own name is the typed one: the refused Save wrote the identity half before the
      // revision guard refused the extras half (user_directory.py:989 runs before :990), so the reload
      // re-seeds the draft onto the change that was just refused and the other writer's rename is gone.
      assert(afterReload.nameValue === TYPED,
        `the reload left ${JSON.stringify(afterReload.nameValue)} in the field instead of the landed name`);
      assert(afterReload.meta.includes(`Revision ${revision + 1}`), `the stamp reads ${JSON.stringify(afterReload.meta)}`);
      // The re-seeded draft carries a live revision, so the next Save goes through.
      const tRetry = await noticeTick(page);
      await pressSubmit(page);
      const retried = await waitNoticeWritten(page, "ok", "User saved", tRetry, "true");
      const row = await storedRow(page, mintedId);
      assert(row.revision === revision + 2, `the retry left the revision at ${row.revision}`);
      assert(row.personal_name === TYPED, `the retry left ${JSON.stringify(row.personal_name)} stored`);
      assert(!row.personal_name.includes("elsewhere"),
        "the behind-the-back rename survived the conflict it won");
      await capture(page, "07-revision-conflict-reload");
      return {
        conflict, rejectedStatus: rejected[0].status, rejectedCode: probe.code,
        typedValueKept: TYPED, otherWriterLost: BACKSTAB, fieldAfterReload: afterReload.nameValue,
        retried, revisionBefore: revision, revisionAfter: row.revision,
      };
    });

    await scenario("08", "the Password button is its own write: a mismatch leaves nothing, a pair changes it", async () => {
      const selector = `[data-admin-user-password="${mintedId}"]`;
      await setField(page, "admin-user-password", PASSWORD);
      await setField(page, "admin-user-password-confirm", `${PASSWORD}x`);
      const tMiss = await noticeTick(page);
      const wBase = netWrites.length;
      await clickControl(page, selector, "the Password button");
      const mismatch = await waitNoticeWritten(page, "error", "do not match", tMiss, "true");
      assert(mismatch.includes("p. 73"), `the mismatch refusal carries no citation: ${JSON.stringify(mismatch)}`);
      const mismatchWrites = wroteTo(wBase, "/password").length;
      assert(mismatchWrites === 0, "a mismatched confirmation still reached the store");
      const before = await storedRow(page, mintedId);
      await setField(page, "admin-user-password", PASSWORD);
      await setField(page, "admin-user-password-confirm", PASSWORD);
      const tChange = await noticeTick(page);
      const wPair = netWrites.length;
      await clickControl(page, selector, "the Password button");
      const changed = await waitNoticeWritten(page, "ok", "Password changed", tChange, "true");
      const pairWrites = wroteTo(wPair, "/password");
      assert(pairWrites.length === 1 && pairWrites[0].status === 200,
        `the matched pair wrote ${JSON.stringify(pairWrites)}`);
      assert(/^password changed/i.test(changed) && !/ but /i.test(changed),
        `the password half reported ${JSON.stringify(changed)}`);
      const panel = await readUsersPanel(page);
      assert(panel.passwordValue === "" && panel.passwordConfirmValue === "",
        `the panel kept the credential: ${JSON.stringify([panel.passwordValue, panel.passwordConfirmValue])}`);
      const row = await storedRow(page, mintedId);
      assert(row.revision === before.revision,
        `the credential write moved the directory revision ${before.revision} -> ${row.revision}`);
      // The identity half is whatever scenario 07 left stored; what this leg witnesses is that a
      // credential write does not touch it. Comparing to the row read seconds before keeps the two
      // scenarios independent.
      assert(row.personal_name === before.personal_name,
        `the password write changed the account row: ${JSON.stringify([before.personal_name, row.personal_name])}`);
      await capture(page, "08-password-half-mismatch-and-change");
      return {
        mismatch, mismatchWrites,
        changed, changedStatus: pairWrites[0].status, entriesAfter: [panel.passwordValue, panel.passwordConfirmValue],
        revisionBefore: before.revision, revisionAfter: row.revision,
      };
    });

    await scenario("09", "six nodes are refused before any write, two save, and the walk deletes its row", async () => {
      await pickResourceMode(page, "selected");
      const opened = await readUsersPanel(page);
      assert(opened.resourceMode === "selected", `the mode radio did not take: ${JSON.stringify(opened.resourceMode)}`);
      assert(opened.resourceCount.includes("/ 5") && opened.resourceCount.includes("p. 59"),
        `the node counter reads ${JSON.stringify(opened.resourceCount)}`);
      await setField(page, "admin-user-nodes", "R1, R2, R3, R4, R5, R6");
      const tCap = await noticeTick(page);
      const wBase = netWrites.length;
      await pressSubmit(page);
      const capped = await waitNoticeWritten(page, "error", "up to five resource nodes", tCap, "true");
      assert(capped.includes("p. 59"), `the node refusal carries no citation: ${capped}`);
      assert(netSince(wBase).filter((entry) => entry.path.startsWith(USERS_API)).length === 0,
        `an over-cap draft still reached the store: ${JSON.stringify(netSince(wBase))}`);
      const afterCap = await storedRow(page, mintedId);
      assert(afterCap.resource_nodes?.length !== 6, "the refused draft stored six nodes");

      await setField(page, "admin-user-nodes", "R1, R2");
      const tTwo = await noticeTick(page);
      await pressSubmit(page);
      await waitNoticeWritten(page, "ok", "User saved", tTwo, "true");
      const two = await storedRow(page, mintedId);
      assert(JSON.stringify(two.resource_nodes) === JSON.stringify(["R1", "R2"]),
        `the store holds ${JSON.stringify(two.resource_nodes)}`);
      assert(two.resource_all_access === false, "a selected-node account also holds All Resources");
      const boxPanel = await readUsersPanel(page);
      assert(boxPanel.nodesFieldValue === "R1, R2", `the nodes field reads back ${JSON.stringify(boxPanel.nodesFieldValue)}`);
      assert(boxPanel.resourceCount.includes("2 / 5"), `the counter reads ${JSON.stringify(boxPanel.resourceCount)}`);

      await pickResourceMode(page, "none");
      const tNone = await noticeTick(page);
      await pressSubmit(page);
      await waitNoticeWritten(page, "ok", "User saved", tNone, "true");
      const none = await storedRow(page, mintedId);
      assert((none.resource_nodes ?? []).length === 0 && none.resource_all_access === false,
        `No Resources left ${JSON.stringify([none.resource_nodes, none.resource_all_access])}`);

      await pickResourceMode(page, "all");
      const tAll = await noticeTick(page);
      await pressSubmit(page);
      await waitNoticeWritten(page, "ok", "User saved", tAll, "true");
      const all = await storedRow(page, mintedId);
      assert(all.resource_all_access === true, "All Resources did not set the flag the panel sends");
      const afterAll = await readUsersPanel(page);
      assert(afterAll.resourceCount === "", "the five-node counter is still painted in All Resources mode");

      // Cleanup: the panel's own Delete, and the shipped directory back exactly as the opening read found it.
      const tDelete = await noticeTick(page);
      await clickControl(page, `[data-admin-user-delete="${mintedId}"]`, "the Delete button");
      const removed = await waitNoticeWritten(page, "ok", "removed", tDelete, rowTally(0));
      assert(removed.includes(LOGIN), `the cleanup delete reads ${JSON.stringify(removed)}`);
      // One click took the account: p. 76's "Click Yes" never appears on this surface, so the walk
      // books the missing confirmation step as a reading rather than passing it off as the guide's.
      assert(dialogs.length === 0, `a confirmation dialog interrupted the delete: ${JSON.stringify(dialogs)}`);
      const final = await rest(page, "GET", USERS_API);
      // Stronger than the empty-directory claim it replaces: the walk's row is gone and every persona row the
      // run opened with is still there, so a Delete that had taken a neighbour instead of its own account would
      // fail here rather than leave a shorter list to be read as cleanup.
      assert([...seededLogins].sort().join(",") === (final.users ?? []).map((row) => row.login_name).sort().join(","),
        `cleanup left ${JSON.stringify((final.users ?? []).map((row) => row.login_name))} against the seeded ${JSON.stringify(seededLogins)}`);
      await capture(page, "09-node-modes-and-cleanup");
      return {
        capped, nodesAfterCap: afterCap.resource_nodes, twoNodes: two.resource_nodes,
        noneNodes: none.resource_nodes, allFlag: all.resource_all_access,
        checkboxes: boxPanel.resourceNodes.length, deleteNotice: removed, dialogs: dialogs.length,
        rowsLeft: (final.users ?? []).length, revision: all.revision,
      };
    });

    report.mintedDuringRun = [LOGIN];
    report.noiseAttribution = {
      apiFailures: attributeWitnessNoise(report, "apiFailures", [
        {
          scenario: "06", urlPath: `${USERS_API}/${mintedId}/profiles`, status: 403,
          reason: "the Edit dialog was saved with the built-in Admin Superuser profile, which p. 60 reserves to an Admin Superuser",
        },
        {
          scenario: "07", urlPath: `${USERS_API}/${mintedId}`, status: 409,
          reason: "the panel's own Save carried the revision another writer had already spent",
        },
        {
          scenario: "07", urlPath: `${USERS_API}/${mintedId}`, status: 409,
          reason: "the harness re-sent that stale revision to read the code off the route answer",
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
