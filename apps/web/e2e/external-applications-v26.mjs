#!/usr/bin/env node
/**
 * Browser E2E for the Tools menu of the Version 26 external-application dictionary.
 *
 * Help v26 Ch. 11, "Launching External Applications" (corpus 22970-23101, printed pp. 1-3 of 31),
 * says "You can add menu items for other applications to the Tools menu in P6 Professional" (22976)
 * and gives the row seven tags (23040-23096). Matrix row 113 asks the browser two things: that the
 * menu shows the administrator's entries the way the served dictionary describes them, and that
 * pressing one says what this deployment actually did. Chapter 14 (printed pp. 31 and 35 of 49,
 * corpus 26202-26204 and 26415-26417) gives the two boxes that decide who may write.
 *
 * Everything here runs against the real preview runtime: the rows are created through the served
 * `/api/projects/<id>/external-applications` routes from the signed-in page, the menu is the shell's
 * own render of the served `/menu` read, and the window is the module the served bundle loads. No
 * fixture is injected and no response is mocked.
 *
 * HS-014b: the entitlement box cannot be opened for the persona this walk signs in as, measured on
 * 2026-12-24 against this repository's own managed preview at 8f4cd94db. POST /administration/users
 * answers 200 but mints its own id ("usr-88487e883055eb77" for login_name "hs014b7.dir"); the session the
 * preview's role picker signs in as is the literal "preview-admin"; PATCH of that id answers
 * 404 USER_NOT_FOUND; and the one project row shape the write path consults — a project profile whose
 * project_id is empty — the served route refuses with 409 PROFILE_SCOPE_MISMATCH. So this file writes the
 * two boxes through the product's own SecurityProfileStore.assign_profile, the same store call that PATCH
 * makes, and proves the served PATCH for a directory account it can address (report.entitlement.servedRoute).
 * Every consequence of those rows is read over HTTP by the walk: the Ch.14 refusal before them (scenario
 * 01), the writes after them (02, 05, 07, 09), and a role without them (10).
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4203 CUBI_TESTED_CODE_SHA=<sha> node e2e/external-applications-v26.mjs
 *
 * CUBI_PREVIEW_URL is for a repeat against a server someone else booted; without it the witness boots its
 * own, which is also the only shape the entitlement precondition can run against (HS014B_ENTITLEMENT_UNAVAILABLE).
 * The archived driver this unit replaces is
 * docs/workspace/evidence/line3-tools003-external-applications-2026-12-15/tools003-browser-witness.sh.
 */

import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

// HS-014: no default address. `ensurePreview` either attaches to a preview the caller exported or boots a managed
// one on a free port with its own temp database, and `baseUrl` is what it resolved to. The old literal pointed at a
// localhost port that a CI runner has nothing listening on, so the health poll below failed before scenario one.
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
// `evidenceDir` is dated by `CUBI_EVIDENCE_DATE`, whose default is a directory committed to this repository. A
// witness job runs inside that checkout, so without this gate the run overwrites the evidence its own register row
// cites - the leak HS-013 closed for `remote-exchange-v26` and found in the frames as well as the JSON.
const writesCommittedEvidence = process.env.CI !== "true" && process.env.CI !== "1";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-15";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "external-applications-v26");
const evidenceDir =
  process.env.CUBI_EVIDENCE_DIR
  || join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence",
          `line3-tools003-external-applications-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
if (writesCommittedEvidence) mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
// Help 22999: "Each node must have a unique name." The stamp keeps a re-run from colliding with a
// dictionary another round left in the same database.
const nameNoDefault = `TOOLS003-E2E-NOOPEN-${stamp}`;
const nameMain = `TOOLS003-E2E-MAIN-${stamp}`;
const nameHidden = `TOOLS003-E2E-HIDDEN-${stamp}`;
const nameProject = `TOOLS003-E2E-PROJ-${stamp}`;
const labelNoDefault = "TOOLS003 E2E Calc";
const labelMain = "TOOLS003 E2E Status Report";
const labelHidden = "TOOLS003 E2E Hidden";
const labelProject = "TOOLS003 E2E Project Register";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];
// scenario() sits at module scope and main() keeps its Page locally, so the failure path had no handle on
// the page it needed to picture. r9 proved that by printing "ReferenceError: page is not defined" instead
// of the screenshot it was asked to take.
let currentPage = null;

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
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    // A witness that says only "timed out" cannot be root-caused. The page state at the moment of the
    // failure is the evidence, so it is captured here rather than guessed at afterwards. Guarded: a
    // screenshot problem must not replace the real error.
    try {
      if (currentPage) await capture(currentPage, `${id}-failure`);
    } catch (captureError) {
      log(`  capture ${id}-failure failed: ${String(captureError).slice(0, 120)}`);
    }
    throw error;
  }
}

async function capture(page, name) {
  const file = `external-applications-v26/${name}.png`;
  await page.screenshot(file);
  if (writesCommittedEvidence) {
    copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  }
  screenshots.push(`${name}.png`);
  return file;
}

/** One served call made by the signed-in page, so the session cookie is the persona's own. */
async function api(page, method, path, { body, headers } = {}) {
  const script = `(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: ${JSON.stringify({ "Content-Type": "application/json", ...(headers ?? {}) })},
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    let parsed = null;
    try { parsed = await response.json(); } catch { parsed = null; }
    return { status: response.status, body: parsed };
  })()`;
  return page.evaluate(script, { awaitPromise: true });
}

function root(scope = "") {
  return `/api/projects/${encodeURIComponent(PROJECT)}/external-applications${scope}`;
}

/** Help's seven tags, in Help's own Y/N spelling (23042-23096). */
function entryBody(overrides = {}) {
  return {
    entry_name: nameMain,
    menu_name: labelMain,
    api_application: "Y",
    application: "C:\\windows\\system32\\calc.exe",
    working_dir: "C:\\windows\\system32",
    parameters: '/user=$USER /ids=$PROJECT_IDS /codes=$PROJECT_CODES /lang=$LANGUAGE /pw=$AESPASSWORD /db=$CURRENT_DBNAME',
    enable_if_no_projects: "Y",
    visible_in_menu: "Y",
    sort_order: 10,
    ...overrides,
  };
}

/** The Tools popup as the shell rendered it, including the dictionary rows it was served. */
const toolsMenuState = `(() => {
  const host = document.querySelector("[data-desktop-host]");
  const popup = host?.querySelector('[data-desktop-popup="tools"]');
  const trigger = host?.querySelector('[data-desktop-menu="tools"]');
  const items = [...(popup?.querySelectorAll("[data-desktop-item]") ?? [])].map((element) => ({
    id: element.dataset.desktopItem ?? null,
    label: (element.querySelector(".cp-menubar-item-label")?.textContent ?? "").trim(),
    reason: (element.querySelector(".cp-menubar-item-reason")?.textContent ?? "").trim(),
    title: element.getAttribute("title") ?? "",
    disabled: element.hasAttribute("disabled"),
    application: element.dataset.desktopApplication ?? null,
    scope: element.dataset.desktopApplicationScope ?? null,
    painted: element.getClientRects().length > 0,
  }));
  return {
    popupOpen: Boolean(popup) && !popup.hidden,
    expanded: trigger?.getAttribute("aria-expanded") ?? null,
    triggerLabel: (trigger?.textContent ?? "").trim(),
    items,
    applicationItems: items.filter((item) => item.application),
  };
})()`;

const dialogState = `(() => {
  const dialog = document.querySelector("[data-external-application-dialog]");
  const notice = dialog?.querySelector("[data-external-application-notice]");
  const rect = dialog?.getBoundingClientRect();
  return {
    inDom: Boolean(dialog),
    open: Boolean(dialog?.open),
    classes: dialog?.className ?? null,
    heading: (dialog?.querySelector("h2")?.textContent ?? "").trim(),
    noticeState: notice?.dataset.externalApplicationNotice ?? null,
    notice: (notice?.textContent ?? "").trim(),
    facts: [...(dialog?.querySelectorAll(".cp-external-application-facts tr") ?? [])].map((tr) => ({
      label: (tr.querySelector("th")?.textContent ?? "").trim(),
      value: (tr.querySelector("td")?.textContent ?? "").trim(),
    })),
    command: dialog?.querySelector(".cp-external-application-cmd")?.textContent ?? null,
    closeLabel: (dialog?.querySelector('[data-external-application-action="close"]')?.textContent ?? "").trim(),
    box: rect ? { x: rect.x, y: rect.y, width: rect.width, height: rect.height } : null,
  };
})()`;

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
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1400);
  await setLanguage(page, "en");
  await page.waitForSelector('[data-desktop-host] [data-desktop-menu="tools"]', "Tools menu trigger", 20000);
}

async function openToolsMenu(page) {
  const clicked = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-host] [data-desktop-menu="tools"]');
    if (!trigger) return false;
    trigger.click();
    return true;
  })()`);
  // Returning false here used to be silent, and a 20-second wait for a popup that was never clickable
  // followed. Say which of the two situations the page is actually in.
  assert(clicked, "Tools menu trigger is not in the DOM");
  try {
    await page.waitFor(
      `document.querySelector('[data-desktop-host] [data-desktop-popup="tools"]')?.hidden === false`,
      "Tools popup open",
      20000,
    );
  } catch (error) {
    // Sample the menu's own attributes for a few seconds, then press once more. A popup that was open
    // and went hidden is a re-render closing it; a popup that never left hidden is a build-order
    // problem. The trace is what tells those two stories apart, so it travels with the error.
    const trace = await page.evaluate(`(async () => {
      const snap = () => {
        const trigger = document.querySelector('[data-desktop-host] [data-desktop-menu="tools"]');
        const popups = [...document.querySelectorAll('[data-desktop-host] [data-desktop-popup="tools"]')];
        return {
          hosts: document.querySelectorAll('[data-desktop-host]').length,
          trigger: trigger ? (trigger.getAttribute('aria-expanded') ?? 'null') : 'missing',
          popups: popups.length,
          hidden: popups.map((p) => p.hidden),
          items: popups.reduce((n, p) => n + p.querySelectorAll('button').length, 0),
        };
      };
      const before = snap();
      const trigger = document.querySelector('[data-desktop-host] [data-desktop-menu="tools"]');
      trigger?.click();
      const samples = [];
      for (let i = 0; i < 20; i += 1) {
        await new Promise((resolve) => setTimeout(resolve, 300));
        samples.push(snap());
        if (samples.at(-1).hidden.some((h) => h === false)) break;
      }
      return { before, afterSecondClick: samples.at(-1), reopened: samples.at(-1).hidden.some((h) => h === false), samples };
    })()`, { awaitPromise: true });
    throw new Error(`${error} | menu trace ${JSON.stringify(trace)}`);
  }
  await sleep(400);
  return page.evaluate(toolsMenuState);
}

/**
 * The Tools popup with the row count the scenario is about to compare, or a failure that says what it saw.
 *
 * The shell refills the menu from an async `/menu` read after a document load, and nothing in the page says when
 * that read has landed: `main.ts:8553` writes the rows into a module variable that the popup builder reads at click
 * time, so a popup opened shortly after `reloadWorkspace` can legitimately be empty. Measured on 2026-12-24: four
 * boots of this file, two painting both surviving rows at scenario 09 and two painting none, on the same code. A walk
 * that ends `menu rows after delete []` says nothing about the delete. So this reads the served menu before it clicks
 * - the same order scenario 03 uses and the reason that scenario never flaked - then re-opens the popup in the same
 * document, and reloads once, before the row set is declared wrong. The strict comparison stays where it was, in the
 * scenario that owns it.
 */
async function openToolsMenuWithRows(page, expected, label) {
  const attempts = [];
  for (let round = 0; round < 5; round += 1) {
    if (round === 3) {
      await reloadWorkspace(page);
    } else if (round > 0) {
      await sleep(1200);
      await closeToolsMenu(page);
    }
    // Both halves travel with the failure: a popup that paints nothing while /menu answers two rows is a shell
    // problem, and a popup that matches an empty /menu is a served one. Guessing which, from a log that says
    // only "[]", is what made the archived 09 failures unreadable.
    const served = await readMenu(page);
    const state = await openToolsMenu(page);
    attempts.push({
      popup: state.applicationItems.map((item) => item.application),
      everyPopupRow: state.items.map((item) => item.label),
      served: served.map((row) => row.entry_name),
    });
    if (state.applicationItems.length === expected) return state;
  }
  throw new Error(`${label}: five attempts never painted ${expected} rows - ${JSON.stringify(attempts)}`);
}

/** Dismisses an open Tools popup so the next trigger click opens it instead of closing it. */
async function closeToolsMenu(page) {
  await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-host] [data-desktop-menu="tools"]');
    const open = [...document.querySelectorAll('[data-desktop-host] [data-desktop-popup="tools"]')]
      .some((popup) => popup.hidden === false);
    if (open && trigger) trigger.click();
    return open;
  })()`);
}

async function readRegister(page, scope = "") {
  const result = await api(page, "GET", root(scope));
  assert(result.status === 200, `register${scope} read status ${result.status}`);
  return (result.body?.applications ?? []).map((row) => ({
    entry_name: row.entry_name,
    menu_name: row.menu_name,
    scope: row.scope,
    sort_order: row.sort_order,
    visible_in_menu: row.visible_in_menu,
    revision: row.revision,
  }));
}

async function readMenu(page, query = "") {
  const result = await api(page, "GET", `${root()}/menu${query}`);
  assert(result.status === 200, `menu read status ${result.status}`);
  return result.body?.items ?? [];
}

/** Re-reads the shell's cache the only way the product does: a full document load of the window. */
async function reloadWorkspace(page) {
  await page.navigate(`${baseUrl}/app?project=${PROJECT}&view=live`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace reload");
  await sleep(1500);
}

// ── HS-014b: the entitlement precondition, measured rather than assumed ──────────────────────────
const DENIED = "EXTERNAL_APPLICATION_PRIVILEGE_DENIED";
const GLOBAL_BOX = "global.administer_global_external_applications";
const PROJECT_BOX = "project.administer_project_external_applications";
const ADMIN = `/api/projects/${encodeURIComponent(PROJECT)}/administration`;
// This walk sits at <checkout>/apps/web/e2e, so three levels up is the tree whose src/ the store import needs.
const checkoutRoot = resolve(fileURLToPath(new URL(".", import.meta.url)), "..", "..", "..");

/** The repository's own python rule (apps/web/e2e/preview-e2e.mjs:1877), restated because it is not exported. */
function pythonCommand() {
  const configured = process.env.CUBI_PYTHON?.trim();
  if (configured) return { executable: configured, prefix: [] };
  if (process.platform === "win32") return { executable: "py", prefix: ["-3"] };
  return { executable: "python3", prefix: [] };
}

/**
 * One `user_security_profiles` row per entry of `rows`, written by the product's own store.
 *
 * Not a hand-written INSERT: SecurityProfileStore owns the statement and the dialect, so a schema change
 * moves this precondition with the product instead of leaving the witness granted on stale SQL. The
 * database path travels as argv so a Windows path never has to survive two layers of quoting.
 */
function assignmentScript() {
  return [
    "import json, sqlite3, sys, datetime",
    "from construction_pm.preview.storage import PREVIEW_TENANT_ID",
    "from construction_pm.security_profiles import SecurityProfileStore",
    "rows = json.loads(sys.argv[2])",
    "when = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')",
    "connection = sqlite3.connect(sys.argv[1], timeout=20, isolation_level=None)",
    "try:",
    "    store = SecurityProfileStore(connection, dialect='sqlite')",
    "    for row in rows:",
    "        store.assign_profile(",
    "            tenant_id=PREVIEW_TENANT_ID, user_id=row['user_id'], scope=row['scope'],",
    "            project_id=row['project_id'], profile_id=row['profile_id'],",
    "            actor_id='tools003-witness', when=when, obs_id='',",
    "        )",
    "        print('assigned', row['scope'], repr(row['project_id']), row['profile_id'], row['user_id'])",
    "finally:",
    "    connection.close()",
  ].join("\n");
}

function writeAssignmentRows(database, rows) {
  const command = pythonCommand();
  const done = spawnSync(
    command.executable,
    [...command.prefix, "-c", assignmentScript(), database, JSON.stringify(rows)],
    {
      cwd: checkoutRoot,
      encoding: "utf8",
      env: { ...process.env, PYTHONPATH: join(checkoutRoot, "src"), PYTHONIOENCODING: "utf-8" },
    },
  );
  assert(done.status === 0, `store assignment exited ${done.status}: ${(done.stderr ?? "").slice(0, 400)}`);
  return (done.stdout ?? "").trim().split("\n").filter(Boolean);
}

/**
 * Open the two Ch.14 boxes for the persona, and record what the served surface can and cannot do.
 *
 * The write path consults two gates that disagree about the project id. privilege_gates.py:626 with :789
 * asks for the box against the request's own project, so it wants a project profile keyed to
 * "preview-rps-01". ExternalApplicationAPI._authorize_write (external_application_api.py:415) reaches
 * security_write_allowed through preview/runtime.py:3337, which builds a TargetUser from the actor alone
 * (administration_api.py:1439) and calls can() without a project id (security_profiles.py:1717) — so it
 * wants the same profile with an empty project_id. Measured 2026-12-24: only the named row answers
 * 403 EXTERNAL_APPLICATION_PRIVILEGE_DENIED, only the empty row answers 403 PRIVILEGE_DENIED, both rows
 * answer 200. The served route writes the named row and refuses the empty one with PROFILE_SCOPE_MISMATCH,
 * so the empty row is a precondition this harness has to place and a named product finding on the follow-up
 * list — not something this walk claims the Admin > Users window can do.
 */
async function grantChapter14(page) {
  const database = witness?.runtime?.database ?? "";
  if (!database) {
    throw new Error(
      "HS014B_ENTITLEMENT_UNAVAILABLE: the Ch.14 precondition writes the persona's assignment rows into the " +
      "managed preview's own SQLite file, and CUBI_PREVIEW_URL attaches a server this harness has no path to.",
    );
  }

  const before = await api(page, "GET", `${ADMIN}/security/effective`);
  assert(before.status === 200, `effective read before the grant: ${before.status}`);
  const persona = before.body?.user_id ?? "";
  assert(typeof persona === "string" && persona.length > 0, `persona id from the effective read: ${JSON.stringify(persona)}`);
  const beforeGrants = before.body?.effective_privileges ?? {};
  assert(!(beforeGrants.global ?? []).includes(GLOBAL_BOX),
    `the persona already holds ${GLOBAL_BOX}; scenario 01's 403 cannot be the box deciding`);

  // Help's own procedure first: Admin > Security Profiles, one Ch.14 box per profile, both scopes served.
  const profiles = {};
  for (const [scope, box, label] of [
    ["global", GLOBAL_BOX, "TOOLS003 CH14 GLOBAL"],
    ["project", PROJECT_BOX, "TOOLS003 CH14 PROJECT"],
  ]) {
    const made = await api(page, "POST", `${ADMIN}/security-profiles`, { body: { scope, name: label, privileges: [box] } });
    assert(made.status === 200, `create ${scope} profile: ${made.status} ${JSON.stringify(made.body?.code ?? "")}`);
    assert((made.body?.profile?.privileges ?? []).join(",") === box,
      `${scope} profile privileges ${JSON.stringify(made.body?.profile?.privileges)}`);
    assert(made.body?.profile?.is_builtin === false, `${scope} profile came back built-in`);
    profiles[scope] = made.body.profile.profile_id;
  }

  // Prove the served assignment route on an account it can address, while the persona still holds the coarse
  // administrator bridge. Assigning any profile to the persona takes that bridge away, measured 403 on
  // POST /administration/users afterwards, which is why this proof runs before the grant and not after it.
  const directory = await api(page, "POST", `${ADMIN}/users`, {
    body: {
      login_name: "tools003.e2e.dir", personal_name: "TOOLS003 directory account",
      password: "Tools003!e2e!witness", password_confirm: "Tools003!e2e!witness", modules: ["engineering"],
    },
  });
  const directoryId = directory.body?.user?.user_id ?? "";
  assert([200, 201].includes(directory.status) && directoryId.startsWith("usr-"),
    `directory account: ${directory.status} ${JSON.stringify(directory.body?.code ?? directory.body).slice(0, 180)}`);
  const servedRoute = {};
  for (const [name, request] of [
    ["global", { scope: "global", profile_id: profiles.global, project_id: "" }],
    ["projectNamed", { scope: "project", profile_id: profiles.project, project_id: PROJECT }],
    ["projectEps", { scope: "project", profile_id: profiles.project, project_id: "" }],
  ]) {
    const answer = await api(page, "PATCH", `${ADMIN}/users/${directoryId}/profiles`, { body: request });
    servedRoute[name] = { status: answer.status, code: answer.body?.code ?? null };
  }
  assert(servedRoute.global.status === 200, `served global assignment ${JSON.stringify(servedRoute.global)}`);
  assert(servedRoute.projectNamed.status === 200, `served project assignment ${JSON.stringify(servedRoute.projectNamed)}`);
  assert(servedRoute.projectEps.status === 409 && servedRoute.projectEps.code === "PROFILE_SCOPE_MISMATCH",
    `served EPS project assignment ${JSON.stringify(servedRoute.projectEps)} — the reading this precondition rests on changed`);

  const assignmentRows = writeAssignmentRows(database, [
    { user_id: persona, scope: "global", project_id: "", profile_id: profiles.global },
    { user_id: persona, scope: "project", project_id: PROJECT, profile_id: profiles.project },
    { user_id: persona, scope: "project", project_id: "", profile_id: profiles.project },
  ]);

  const after = await api(page, "GET", `${ADMIN}/security/effective`);
  assert(after.status === 200, `effective read after the grant: ${after.status}`);
  assert(after.body?.user_id === persona, `the effective read speaks for ${after.body?.user_id}, not ${persona}`);
  assert(after.body?.global_profile_id === profiles.global, `global profile after the grant: ${after.body?.global_profile_id}`);
  const grants = after.body?.effective_privileges ?? {};
  assert((grants.global ?? []).includes(GLOBAL_BOX), `global privileges after the grant ${JSON.stringify(grants.global)}`);
  assert((grants.project ?? []).includes(PROJECT_BOX), `project privileges after the grant ${JSON.stringify(grants.project)}`);

  return {
    persona,
    database,
    profiles,
    directoryAccount: directoryId,
    servedRoute,
    assignmentRows,
    effectiveBefore: { global: (beforeGrants.global ?? []).length, project: (beforeGrants.project ?? []).length },
    effectiveAfter: { global: (grants.global ?? []).length, project: (grants.project ?? []).length },
  };
}

let report = null;

// Every exit path serialises through here, once, after the stamp: the artifact directory always, the committed
// dated evidence directory only outside CI.
function writeArtifacts() {
  writeFileSync(join(outDir, "external-applications-v26.json"), JSON.stringify(report, null, 2));
  if (writesCommittedEvidence) {
    writeFileSync(join(evidenceDir, "tools003-external-applications-v26.json"), JSON.stringify(report, null, 2));
  }
}

async function main() {
  // Booted before the first request that needs the runtime, so the health poll below asks a preview that exists.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  currentPage = page;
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

  report = {
    contract: "cubi-tools003-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    project: PROJECT,
    entries: { nameNoDefault, nameMain, nameHidden, nameProject },
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, "Project administrator");

    await scenario("01", "فرهنگ خالی: منوی Tools هیچ ردیف برنامه‌ای ندارد و خواندن‌ها فهرست خالی می‌دهند", async () => {
      const global = await readRegister(page);
      const project = await readRegister(page, "/project");
      const menu = await readMenu(page);
      const state = await openToolsMenu(page);
      assert(state.popupOpen, "the Tools popup never opened");
      assert(state.applicationItems.length === 0, `dictionary rows on an empty register: ${JSON.stringify(state.applicationItems)}`);
      assert(global.length === 0 && project.length === 0 && menu.length === 0, `seeded rows ${JSON.stringify({ global, project, menu })}`);
      // HS-014b: the red the grant below removes. Nothing has been assigned to this persona yet, so Ch.14
      // says no in both scopes — and, per the same chapter, a refusal stores nothing.
      const preGrant = [];
      for (const [suffix, scope] of [["G", ""], ["P", "/project"]]) {
        const attempt = await api(page, "POST", root(scope), {
          body: entryBody({ entry_name: `TOOLS003-E2E-PREGRANT-${suffix}-${stamp}`, menu_name: "TOOLS003 pre-grant" }),
          headers: { "Idempotency-Key": `tools003-e2e-pregrant-${suffix}-${stamp}` },
        });
        preGrant.push({ scope: scope ? "project" : "global", status: attempt.status, code: attempt.body?.code ?? null });
      }
      assert(preGrant.every((row) => row.status === 403 && row.code === DENIED), `pre-grant writes ${JSON.stringify(preGrant)}`);
      const leftBehind = await readRegister(page);
      const leftBehindProject = await readRegister(page, "/project");
      assert(leftBehind.length === 0 && leftBehindProject.length === 0,
        `refused writes stored rows ${JSON.stringify({ leftBehind, leftBehindProject })}`);
      await capture(page, "01-empty-tools-menu");
      return { global: global.length, project: project.length, menu: menu.length, triggerLabel: state.triggerLabel, preGrant };
    });

    // The entitlement precondition runs between the refusal it measures and the writes that need it. Its own
    // numbers go to report.entitlement so the artifact shows how the box was opened, not only that it was.
    report.entitlement = await grantChapter14(page);

    await scenario("02", "چهار ورای فرهنگ با هفت تگ Help و کلید Idempotency ساخته می‌شود (سه سراسری، یک پروژه‌ای)", async () => {
      const creates = [
        { path: root(), body: entryBody({ entry_name: nameNoDefault, menu_name: labelNoDefault, enable_if_no_projects: "N", parameters: "/ids=$PROJECT_IDS", sort_order: 5 }), key: `tools003-e2e-noopen-${stamp}` },
        { path: root(), body: entryBody({ entry_name: nameMain, menu_name: labelMain, sort_order: 10 }), key: `tools003-e2e-main-${stamp}` },
        { path: root(), body: entryBody({ entry_name: nameHidden, menu_name: labelHidden, visible_in_menu: "N", sort_order: 20 }), key: `tools003-e2e-hidden-${stamp}` },
        { path: root("/project"), body: entryBody({ entry_name: nameProject, menu_name: labelProject, sort_order: 30 }), key: `tools003-e2e-proj-${stamp}` },
      ];
      const made = [];
      for (const create of creates) {
        const result = await api(page, "POST", create.path, { body: create.body, headers: { "Idempotency-Key": create.key } });
        assert(result.status === 200 || result.status === 201, `create ${create.body.entry_name} status ${result.status} ${JSON.stringify(result.body)}`);
        made.push({ entry: result.body?.entry_name ?? null, revision: result.body?.revision ?? null, scope: result.body?.scope ?? null });
      }
      assert(made.every((item) => item.revision === 1), `created revisions ${JSON.stringify(made)}`);
      // Help 22999 wants unique names; the register now holds four, and the hidden one is still a row.
      const global = await readRegister(page);
      const project = await readRegister(page, "/project");
      assert(global.length === 3 && project.length === 1, `register sizes ${JSON.stringify({ global, project })}`);
      assert(global.some((row) => row.entry_name === nameHidden && row.visible_in_menu === "N"), `hidden row ${JSON.stringify(global)}`);
      assert(project[0].scope === "project" && project[0].entry_name === nameProject, `project row ${JSON.stringify(project[0])}`);
      const replay = await api(page, "POST", root(), { body: entryBody({ entry_name: nameNoDefault, menu_name: labelNoDefault, enable_if_no_projects: "N", parameters: "/ids=$PROJECT_IDS", sort_order: 5 }), headers: { "Idempotency-Key": `tools003-e2e-noopen-${stamp}` } });
      assert(replay.status === 200 && replay.body?.entry_name === nameNoDefault, `idempotent replay ${replay.status} ${JSON.stringify(replay.body)}`);
      const again = await readRegister(page);
      assert(again.length === 3, `replay created a second row: ${JSON.stringify(again)}`);
      return { made, global: again.length, project: project.length };
    });

    await scenario("03", "پس از بارگذاری صفحه، Tools ردیف‌ها را به ترتیب سرویس‌شده نشان می‌دهد و VisibleInMenu=N در DOM نیست", async () => {
      await reloadWorkspace(page);
      const served = await readMenu(page);
      assert(served.map((row) => row.entry_name).join(",") === `${nameNoDefault},${nameMain},${nameProject}`, `served menu order ${JSON.stringify(served.map((row) => row.entry_name))}`);
      assert(served.every((row) => row.enabled), `served rows with a project open: ${JSON.stringify(served)}`);
      const state = await openToolsMenu(page);
      const listed = state.applicationItems.map((item) => item.label);
      assert(listed.join("|") === [labelNoDefault, labelMain, labelProject].join("|"), `menu labels ${JSON.stringify(listed)}`);
      assert(state.applicationItems.every((item) => item.painted), `menu rows without a layout box: ${JSON.stringify(state.applicationItems)}`);
      assert(!state.items.some((item) => item.label === labelHidden), "the VisibleInMenu=N row is on the menu");
      const hiddenInRegister = (await readRegister(page)).some((row) => row.entry_name === nameHidden);
      assert(hiddenInRegister, "the hidden row left the register as well as the menu");
      assert(state.applicationItems.every((item) => !item.disabled), `disabled rows with a project open: ${JSON.stringify(state.applicationItems)}`);
      const scoped = state.applicationItems.map((item) => `${item.scope}:${item.application}`);
      assert(scoped.join(",") === `global:${nameNoDefault},global:${nameMain},project:${nameProject}`, `row identities ${JSON.stringify(scoped)}`);
      await capture(page, "03-tools-menu-rows");
      return { listed, hiddenStillStored: true, identities: scoped };
    });

    await scenario("04", "فشار روی ردیف: پنجره می‌گوید خط فرمان آماده شد و اجرا نشد، و رمز را ارسال نمی‌کند", async () => {
      await page.click(`[data-desktop-host] [data-desktop-application="${nameMain}"]`);
      await page.waitForSelector("[data-external-application-dialog]", "launch dialog", 20000);
      await page.waitFor(
        `document.querySelector("[data-external-application-notice]")?.dataset.externalApplicationNotice === "resolved"`,
        "resolved notice",
        20000,
      );
      const state = await page.evaluate(dialogState);
      assert(state.open && state.inDom, `dialog not open: ${JSON.stringify({ open: state.open, inDom: state.inDom })}`);
      assert(state.classes.includes("cp-modal-register"), `dialog frame classes ${state.classes}`);
      assert(state.heading === `Launching External Applications — ${nameMain}`, `heading ${state.heading}`);
      assert(/prepared, not executed/.test(state.notice), `notice ${state.notice}`);
      assert(!/launched|started|executed successfully/i.test(state.notice), `notice claims a run: ${state.notice}`);
      const fact = (label) => state.facts.find((item) => item.label === label)?.value ?? null;
      assert(fact("Application") === "C:\\windows\\system32\\calc.exe", `application fact ${fact("Application")}`);
      assert(fact("Working directory") === "C:\\windows\\system32", `working dir fact ${fact("Working directory")}`);
      assert(fact("Parameters as stored").includes("$AESPASSWORD"), `stored parameters ${fact("Parameters as stored")}`);
      assert(fact("Substituted").includes("$USER") && fact("Substituted").includes("$PROJECT_IDS"), `substituted ${fact("Substituted")}`);
      assert(fact("Credentials withheld") === "$AESPASSWORD", `withheld ${fact("Credentials withheld")}`);
      assert(fact("Left unresolved").includes("$CURRENT_DBNAME"), `unresolved ${fact("Left unresolved")}`);
      assert(!fact("Left unresolved").includes("$AESPASSWORD"), "a credential was filed as unresolved instead of withheld");
      assert(fact("Command line").includes("$CURRENT_DBNAME"), "the unresolved token vanished from the line instead of staying named");
      assert(fact("Command line").includes("preview-admin"), `$USER resolved to the session ${fact("Command line")}`);
      assert(fact("Command line").includes(PROJECT), `$PROJECT_IDS resolved to the open project ${fact("Command line")}`);
      assert(fact("Command line").includes("$AESPASSWORD"), "the withheld token vanished from the line instead of staying named");
      assert(fact("Dictionary entry").includes(nameMain) && fact("Dictionary entry").includes("Global dictionary"), `entry fact ${fact("Dictionary entry")}`);
      assert(state.box && state.box.width > 0 && state.box.height > 0, `dialog layout box ${JSON.stringify(state.box)}`);
      await capture(page, "04-launch-resolved");
      return { facts: state.facts.map((item) => item.label), command: fact("Command line") };
    });

    await scenario("05", "ردیف پروژه‌ای پنجرهٔ خودش را با برچسب «این پروژه» باز می‌کند", async () => {
      await page.click(`[data-desktop-host] [data-desktop-application="${nameProject}"]`);
      await page.waitFor(
        `document.querySelector("[data-external-application-notice]")?.dataset.externalApplicationNotice === "resolved"`,
        "project row resolved",
        20000,
      );
      const state = await page.evaluate(dialogState);
      assert(state.heading === `Launching External Applications — ${nameProject}`, `project heading ${state.heading}`);
      const entry = state.facts.find((item) => item.label === "Dictionary entry")?.value ?? "";
      assert(entry.includes(nameProject) && entry.includes("This project"), `project entry fact ${entry}`);
      await capture(page, "05-project-scope-window");
      return { entry, notice: state.notice.slice(0, 160) };
    });

    await scenario("06", "دکمهٔ Close پنجره را از DOM برمی‌دارد", async () => {
      await page.click('[data-external-application-action="close"]');
      await page.waitFor('!document.querySelector("[data-external-application-dialog]")', "dialog removed", 10000);
      const gone = await page.evaluate('document.querySelectorAll("[data-external-application-dialog]").length');
      assert(gone === 0, `dialogs left in the DOM: ${gone}`);
      return { dialogs: gone };
    });

    await scenario("07", "ویرایش با نسخهٔ درست ذخیره و نسخهٔ کهنه 409 می‌شود بدون آنکه رکورد عوض شود", async () => {
      const listed = await readRegister(page);
      const row = listed.find((item) => item.entry_name === nameMain);
      assert(row?.revision === 1, `main revision before PATCH ${JSON.stringify(row)}`);
      const stale = await api(page, "PATCH", `${root()}/${encodeURIComponent(nameMain)}?expected_revision=${row.revision + 5}`, {
        body: entryBody({ menu_name: "TOOLS003 stale rewrite" }),
      });
      assert(stale.status === 409, `stale PATCH status ${stale.status} ${JSON.stringify(stale.body)}`);
      assert(/REVISION/i.test(stale.body?.code ?? ""), `stale code ${stale.body?.code}`);
      const after = (await readRegister(page)).find((item) => item.entry_name === nameMain);
      assert(after?.menu_name === labelMain && after?.revision === 1, `stale write leaked ${JSON.stringify(after)}`);
      const good = await api(page, "PATCH", `${root()}/${encodeURIComponent(nameMain)}?expected_revision=1`, {
        body: entryBody({ menu_name: labelMain, sort_order: 11 }),
      });
      assert(good.status === 200, `guarded PATCH status ${good.status} ${JSON.stringify(good.body)}`);
      assert(good.body?.revision === 2, `revision after PATCH ${good.body?.revision}`);
      return { staleCode: stale.body?.code, afterStale: after?.revision, afterGood: good.body?.revision };
    });

    await scenario("08", "تاریخچهٔ یک ردیف هر نوشتن محافظت‌شده را با شمارهٔ ویرایشش نشان می‌دهد", async () => {
      const result = await api(page, "GET", `${root()}/${encodeURIComponent(nameMain)}/history`);
      assert(result.status === 200, `history status ${result.status}`);
      const events = result.body?.events ?? result.body?.history ?? [];
      assert(Array.isArray(events) && events.length >= 2, `history events ${JSON.stringify(result.body).slice(0, 300)}`);
      const kinds = events.map((event) => event.event_type ?? event.type);
      assert(kinds.some((kind) => /create/i.test(String(kind))), `create event missing ${JSON.stringify(kinds)}`);
      assert(kinds.some((kind) => /update|modify|edit/i.test(String(kind))), `update event missing ${JSON.stringify(kinds)}`);
      const revisions = events.map((event) => event.revision ?? event.record_revision);
      assert(revisions.includes(2), `revisions in history ${JSON.stringify(revisions)}`);
      return { events: events.length, kinds, revisions };
    });

    await scenario("09", "حذف بدون نسخهٔ ردیف رد می‌شود و با نسخهٔ درست ردیف را از فهرست و منو می‌برد", async () => {
      const row = (await readRegister(page)).find((item) => item.entry_name === nameNoDefault);
      const without = await api(page, "DELETE", `${root()}/${encodeURIComponent(nameNoDefault)}`);
      assert(without.status === 400, `unguarded delete status ${without.status} ${JSON.stringify(without.body)}`);
      assert(/REVISION/i.test(String(without.body?.code)), `unguarded delete code ${without.body?.code}`);
      const stale = await api(page, "DELETE", `${root()}/${encodeURIComponent(nameNoDefault)}?expected_revision=${(row?.revision ?? 1) + 4}`);
      assert(stale.status === 409, `stale delete status ${stale.status}`);
      assert((await readRegister(page)).some((item) => item.entry_name === nameNoDefault), "stale delete removed the row");
      const gone = await api(page, "DELETE", `${root()}/${encodeURIComponent(nameNoDefault)}?expected_revision=${row?.revision ?? 1}`);
      assert(gone.status === 200, `guarded delete status ${gone.status} ${JSON.stringify(gone.body)}`);
      assert(!(await readRegister(page)).some((item) => item.entry_name === nameNoDefault), "deleted row is still listed");
      const read = await api(page, "GET", `${root()}/${encodeURIComponent(nameNoDefault)}`);
      assert(read.status === 404, `deleted read status ${read.status}`);
      await reloadWorkspace(page);
      const state = await openToolsMenuWithRows(page, 2, "menu after the guarded delete");
      const listed = state.applicationItems.map((item) => item.application);
      assert(!listed.includes(nameNoDefault), `deleted row still on the menu: ${JSON.stringify(listed)}`);
      assert(listed.join(",") === `${nameMain},${nameProject}`, `menu rows after delete ${JSON.stringify(listed)}`);
      await capture(page, "09-after-guarded-delete");
      return { unguardedStatus: without.status, staleStatus: stale.status, menu: listed };
    });

    await scenario("10", "نقش بدون جعبهٔ فصل ۱۴: منو را می‌خواند اما نوشتن برایش رد می‌شود", async () => {
      await loginAs(page, "Planner");
      const menu = await readMenu(page);
      assert(menu.map((row) => row.entry_name).join(",") === `${nameMain},${nameProject}`, `planner menu read ${JSON.stringify(menu)}`);
      const state = await openToolsMenu(page);
      assert(state.applicationItems.length === 2, `planner sees ${JSON.stringify(state.applicationItems)}`);
      const write = await api(page, "POST", root(), {
        body: entryBody({ entry_name: `TOOLS003-E2E-PLANNER-${stamp}`, menu_name: "TOOLS003 planner write" }),
        headers: { "Idempotency-Key": `tools003-e2e-planner-${stamp}` },
      });
      assert(write.status === 403, `planner write status ${write.status}`);
      const projectWrite = await api(page, "POST", root("/project"), {
        body: entryBody({ entry_name: `TOOLS003-E2E-PLANNER-P-${stamp}`, menu_name: "TOOLS003 planner project write" }),
        headers: { "Idempotency-Key": `tools003-e2e-planner-p-${stamp}` },
      });
      assert(projectWrite.status === 403, `planner project write status ${projectWrite.status}`);
      const leaked = await readRegister(page);
      assert(leaked.length === 2 && leaked.every((row) => row.entry_name !== `TOOLS003-E2E-PLANNER-${stamp}`), `refused writes stored rows ${JSON.stringify(leaked)}`);
      await capture(page, "10-planner-menu-open-write-denied");
      return {
        menuRead: menu.length,
        globalCode: write.body?.code,
        projectCode: projectWrite.body?.code,
        rowsAfter: leaked.length,
      };
    });

    await scenario("11", "پنجره و منو در 1280×720 بدون سرریز رندر می‌شوند", async () => {
      await loginAs(page, "Project administrator");
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await sleep(600);
      const menu = await openToolsMenu(page);
      const popup = await page.evaluate(`(() => {
        const element = document.querySelector('[data-desktop-host] [data-desktop-popup="tools"]');
        const rect = element?.getBoundingClientRect();
        return rect ? { x: rect.x, y: rect.y, width: rect.width, height: rect.height, innerWidth, innerHeight } : null;
      })()`);
      assert(popup && popup.width > 120 && popup.height > 40, `Tools popup box ${JSON.stringify(popup)}`);
      assert(popup.x >= 0 && popup.x + popup.width <= popup.innerWidth + 1, `Tools popup overflows: ${JSON.stringify(popup)}`);
      await page.click(`[data-desktop-host] [data-desktop-application="${nameMain}"]`);
      await page.waitFor(
        `document.querySelector("[data-external-application-notice]")?.dataset.externalApplicationNotice === "resolved"`,
        "resolved notice at 1280x720",
        20000,
      );
      const layout = await page.evaluate(`(async () => {
        const dialog = document.querySelector("[data-external-application-dialog]");
        const rect = dialog?.getBoundingClientRect();
        const rows = [...(dialog?.querySelectorAll(".cp-external-application-facts tr") ?? [])].map((tr) => {
          const box = tr.getBoundingClientRect();
          return { label: (tr.querySelector("th")?.textContent ?? "").trim(), width: box.width, height: box.height };
        });
        return {
          innerWidth,
          innerHeight,
          box: rect ? { x: rect.x, y: rect.y, width: rect.width, height: rect.height } : null,
          rows,
          scrollWidth: document.documentElement.scrollWidth,
          notice: dialog?.querySelector("[data-external-application-notice]")?.getBoundingClientRect().height ?? 0,
        };
      })()`, { awaitPromise: true });
      assert(layout.box && layout.box.width > 200 && layout.box.height > 120, `dialog box at 1280x720 ${JSON.stringify(layout.box)}`);
      assert(layout.box.x >= 0 && layout.box.x + layout.box.width <= layout.innerWidth + 1, `dialog overflows the viewport: ${JSON.stringify(layout.box)}`);
      assert(layout.rows.length === 8, `fact rows rendered ${JSON.stringify(layout.rows.map((row) => row.label))}`);
      assert(layout.rows.every((row) => row.height > 0), `fact rows without a layout box ${JSON.stringify(layout.rows)}`);
      assert(layout.notice > 0, "the prepared-not-executed notice has no layout box");
      assert(layout.scrollWidth <= layout.innerWidth + 1, `page scrolls horizontally at 1280: ${layout.scrollWidth}`);
      assert(menu.applicationItems.length === 2, `menu rows at 1280x720 ${JSON.stringify(menu.applicationItems)}`);
      await capture(page, "11-window-1280x720");
      return { popup: layout.box, rows: layout.rows.length, scrollWidth: layout.scrollWidth };
    });

    assert(exceptions.length === 0, `uncaught page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
    assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
  } finally {
    page.cdp.close();
    chrome.cdp.close();
    await chrome.stop();
  }

  const failed = scenarios.filter((item) => item.status !== "pass");
  log(`\nScenarios: ${scenarios.length - failed.length} passed, ${failed.length} failed`);
  if (failed.length) process.exitCode = 1;
}

function crashRecord(error) {
  // A throw before main's report literal still has to serialise a verdict-readable artifact, so the contract-bearing
  // fields are rebuilt here rather than skipped.
  report = report ?? {
    contract: "cubi-tools003-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    project: PROJECT,
    entries: { nameNoDefault, nameMain, nameHidden, nameProject },
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };
  report.fatal = String(error && error.stack ? error.stack : error);
  report.abortedAt = new Date().toISOString();
  // HS-007's rule: the crash joins the scenario list, because the stamp computes the verdict from that list alone.
  if (!scenarios.some((entry) => entry.status !== "pass")) {
    record("fatal", "the walk threw outside its recorded legs", "fail", { error: report.fatal });
  }
}

async function witnessRun() {
  try {
    await main();
  } catch (error) {
    crashRecord(error);
    process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
    process.exitCode = 1;
  } finally {
    // Released before anything is serialised; line 5's guard refuses a harness that writes its verdict first.
    if (witness?.stop) await witness.stop();
    if (report) {
      report.finishedAt = new Date().toISOString();
      stampWitnessReport(report, scenarios);
      try {
        writeArtifacts();
      } catch (error) {
        process.stderr.write(`report write failed: ${error}\n`);
      }
    }
  }
}

witnessRun().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
