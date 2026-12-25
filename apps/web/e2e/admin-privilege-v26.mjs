#!/usr/bin/env node
/**
 * Row 96 — §5 p. 43's two halves, walked as the served Viewer.
 *
 * Row 95 walked the Admin Categories dialog end to end as the "Project
 * administrator" persona: ten tabs, Add, Rename, Shift, the two confirms, the
 * detach. It also proved, in `tests/test_admin_categories_v26.py:691-818`, that the
 * Add/Edit/Delete Categories box decides the write routes for an account that holds
 * the coarse role. What no witness had done is the other half of the same sentence,
 * in the browser, as the identity Help describes it: the user who can *see* these
 * settings and cannot *edit* them. This row signs in as the served "Viewer" persona
 * and asks the page what it paints, then asks the wire what it answers.
 *
 * Help authority (G57530-01):
 *   - p. 43, verbatim: "While all users can view these settings, a user must have the
 *     have Add/Edit/Delete Categories global privilege to edit them." The doubled
 *     words are the guide's own; the served sentence this row asserts against is the
 *     same one with the stutter removed, because a UI must not ship a typo. The
 *     first half is scenario 06 and 08 here, the second half is scenario 07, 09 and
 *     10;
 *   - catalogue p. 61 `global.add_edit_delete_categories` (the box the §5 tabs write
 *     through, `administration_api.py:96 DICTIONARY_WRITE_PRIVILEGE`), and p. 66
 *     `global.edit_admin_preferences` for the preferences write the same window owns;
 *   - p. 43 "Choose Admin, Admin Categories" for the door this row expects and the
 *     row 92-95 harnesses used - which is exactly where the finding below lives.
 *
 * Two authorities, measured rather than assumed. The client decides the surface from
 * the coarse workspace role (`canAdministerProject`, main.ts:8224, handed to the panel
 * as `canAdmin` at workspace-administration.ts:747 and read at its forty-five gates in
 * that file - 36 `canAdmin ?`, 4 `canAdmin &&`, 5 `!canAdmin`, counted with
 * `grep -oE "canAdmin \?|canAdmin &&|!canAdmin"` - and at workspace-desktop-shell.ts:2130-2156
 * for the whole Admin menu); the
 * server decides each write from the named privilege, with the legacy-role bridge
 * applying only while no global profile is assigned (`security_write_allowed`,
 * administration_api.py:1428-1448, and `_require_category_write` at :2163, whose own
 * comment says reads stay on the scope check "so a viewer can still see the list").
 * This row is the witness that both halves of that split reach the served page.
 *
 * The route layer adds the third leg no preview persona can stand in for in a browser, and it is
 * the finding this row exists to book: an account with the coarse *planner* role, project
 * membership, and a global profile whose `effective_privileges` field literally lists both
 * `global.add_edit_delete_categories` and `global.edit_admin_preferences`, is still refused 403
 * ADMIN_PERMISSION_DENIED on every §5 write and on the preferences write (`tests/
 * test_admin_privilege_v26_wire.py`). Help p. 43 names the privilege as the requirement; in the
 * served build the privilege opens the write path only inside an identity the administration scope
 * already admits, so p. 43's sentence is necessary-but-not-sufficient, and the one read field that
 * publishes the box does not say so. No persona on `/preview/login` holds that role/privilege
 * combination — the page accepts only the six demo tokens (preview/server.py:547-598) — which is
 * exactly why that half lives in the wire witness rather than here.
 *
 * What this walk books rather than smooths over, all of it read off the served page:
 *   - the Viewer has no Admin menu at all (scenario 05), and its
 *     Organization > Dictionaries… row is disabled with the shell's stated reason
 *     "Requires the project administrator role" (workspace-desktop-shell.ts:919,
 *     :1949) - and clicking that disabled row opens nothing (scenario 06);
 *   - as of row 97 that row is the *only* door to the window, and scenario 07 certifies it:
 *     Edit > Assign > "Activity Codes (Dictionaries)…" used to carry the identical command
 *     `admin.dictionaries` with no `disabledReason` (:1478-1482 on `220a012fe`, the head
 *     row 96 landed), which let the
 *     Viewer's own pointer paint [data-administration-page] and read nineteen tabs back -
 *     `categories`, `dictionaries`, `users`, `security`, `matrix`, `audit` among them, in the
 *     witness this file shipped at scenario 07 on that head. Row 97 measured that leak as a
 *     mis-binding rather than as a policy: Help's Assign Toolbar row for this door (printed p. 48,
 *     pages.txt:2948-2952) is the *assign* command, enabled "when the Activities window is active"
 *     (:4180-4182), whose CUBI twin is `tools.activity-codes` (help-toolbar-parity.tsv:18), while
 *     `admin.dictionaries` is Help's Enterprise ▸ Activity Codes (printed p. 50, :4333-4341) - the
 *     Dictionaries Toolbar surface the Organization menu gates on the role. So the door now runs
 *     its own twin, carries the same selection reason as its siblings, and scenario 07 asserts that
 *     pressing it selects the Activity Details Codes tab while the administration page count stands
 *     still and no write goes out. p. 43's view half does not lose a path: the Codes tab is the
 *     dictionary read for the activity, and every §5 route still answers the Viewer's GET with 200
 *     (scenario 06);
 *   - the read-only paint is complete, and after row 97 it is reached the way a Viewer still can:
 *     the administrator leaves the window open and the per-project holding carries it across the
 *     persona switch (scenario 05's finding, rebuilt on purpose at the head of scenario 08). Over
 *     two values the served tab keeps the
 *     category strip, the grid, both rows and the search box, and drops the Add form,
 *     Rename, Shift, Delete and the WBS form (scenario 08). The read is live rather than
 *     frozen: filtering to an unmatched term repaints the count strip to 0 values with
 *     the empty sentence, and clearing it brings both values back, with no write on the
 *     wire between the two reads. Note the seam that took a measurement to find: the
 *     search is handled by the tab's `change` listener (`workspace-administration.ts:9028`
 *     inside the handler at :8840), so a walk that only dispatches `input` sees the grid
 *     stand still and would book that as a Viewer defect. Nothing explained why the
 *     controls were missing until this row: `workspace-administration.ts:6657` returned
 *     the identity-tip notice only, so the shipped source fix adds a
 *     `[data-admin-category-readonly]` notice carrying p. 43's sentence, painted only
 *     when `canAdmin` is false. Scenario 08 asserts it; no other row's witness reads
 *     it, and row 95's footer assertion is an `includes`, which an extra notice cannot
 *     break;
 *   - inheriting the window is not the same as seeing it, and the walk records the difference. On
 *     the head row 97 landed, the persona switch leaves `[data-administration-page]` standing with
 *     ADM-004n's `host.dataset.adminTab` mirror on it and no `[data-admin-body]` at all: the panel
 *     mounts its tabs when the window is *activated*, so the inherited window's strip is empty until
 *     the shell's own `[data-window-tab="administration"]` is pressed. The first pass of scenario 08
 *     read that as a timeout on the categories tab. This is the product being lazy, not a privilege
 *     leak and not a race - a bare presence poll is what lied - so scenario 08 now activates the
 *     window through the shell strip and books what that hands the Viewer in
 *     `inheritedActivation`, on the same STRIP_EXPR poll the administrator waits on in scenario 05;
 *   - the walk's own press is a measurement, not an assumption. The Add is clicked, and the
 *     recorder installed beside it says whether a submit event answered that click on the spot;
 *     only if it did not does the walk fall back to the form's requestSubmit, and the seam that
 *     carried each value is booked in scenario 04's `addNotes`. On the tree this row merged
 *     (2fe1a78e4, ADM-004n) the button click answered nothing at all: that commit began mirroring
 *     the open tab onto the panel's own host element (`host.dataset.adminTab`, :7471 there and :7500
 *     on the head this walk ran) so the shell's tab carrier could answer on a repaint that
 *     paints no body, and the click handler's older `target.closest("[data-admin-tab]")` read
 *     (:7546 there, :7575 on this head; the read itself is from 0337a7ad82) then matched *every*
 *     click inside the panel. The first branch cleared
 *     the notice and the pending delete, repainted, and returned before any body control below it
 *     could answer, so the Delete issued no request and the Add's button lost the browser's
 *     activation step to the repaint that its own swallowed click caused. The walk proved it
 *     read-only: the click reached the document, nothing prevented it, the form was valid and the
 *     button connected, and no submit event followed. The shipped fix scopes that read to a carrier
 *     that is not the host, and `src/workspace-administration.test.ts`
 *     ("a body control's click still answers while the host mirrors the open tab") holds it, with
 *     the same red answer named in its own assertion message when the scoping is removed. After it
 *     the button click carries both Adds again (`pressed:button` twice, no fallback), which is what
 *     makes scenario 04's seeded values a witness of the shipped control rather than of the
 *     harness's patience. This is another line's commit, so the only change here is the two lines
 *     that scope the read; the panel file's own history keeps the credit;
 *   - the wire refusals are privilege answers, and they sit between two validations
 *     rather than in front of them. All four dictionary verbs refuse 403
 *     ADMIN_PERMISSION_DENIED for the Viewer *with* a well-formed body and an
 *     `Idempotency-Key`, where the administrator persona on the identical keyless body
 *     answers 400 ADMIN_IDEMPOTENCY_KEY_REQUIRED (scenario 04) - the key is consulted
 *     after the privilege. A stale `expected_revision` still answers 403, not 409, so the
 *     revision's *value* is consulted after it too (and the administrator's identical
 *     stale write answers 409 ADMIN_DICTIONARY_REVISION_CONFLICT, which is what makes
 *     that ordering visible). But a verb that names no revision at all answers 400
 *     ADMIN_REQUEST_INVALID first, on the dictionary routes and on the preferences route
 *     alike - so the precise rule this row certifies is: presence of a revision before
 *     the privilege, privilege before the revision's value and before the key (scenarios
 *     09 and 10);
 *   - the same ordering hides a payload's own defect from the identity that may not send
 *     it: the Viewer's `code_separator: "|"` preferences write answers 403, while the
 *     administrator's identical body answers 400 INVALID_ADMIN_CURRENCY. Recorded rather
 *     than pursued, because the currency validation is not this row's surface;
 *   - the refusals wrote nothing. The seeded rows keep revision 1 and `updated_by`
 *     preview-admin, the history route holds no event whose actor is preview-viewer,
 *     and the Administrator's cleanup returns the tab to the empty state the run found
 *     (scenario 11);
 *   - the administration reads stay open for that same Viewer, and the payloads
 *     themselves name the gate: /categories, /categories/baseline_type, /dictionaries
 *     and /preferences answer 200, and /users plus /security-profiles carry
 *     `can_edit_users`/`can_edit_security_profiles` false where the administrator's
 *     identical reads say true (scenario 06 and 11). Note what those flags are *not*:
 *     they are the two gates §9 owns, and no administration read publishes a
 *     categories-write flag, which is why the client derives the Categories tab from
 *     the coarse role instead. That is the seam p. 43 sits on, and it is why this row
 *     leaves the server's authority where Help put it.
 *
 * Timing is published, not hidden. The administration GETs on this host measured
 * 0.7-6.6 s while the window itself paints at about 3 s, and an earlier probe read a
 * 3 s wait as a hang. Every wait in this walk is a poll with a recorded beat count,
 * so the artifact carries how long the served page actually took.
 *
 * Nothing here reaches for a platform-owner session and nothing outside the sealed
 * preview project is touched. The only records this run mints are two `baseline_type`
 * values created by the administrator persona in scenario 04 and deleted by the same
 * persona in scenario 11. The Viewer never writes: every Viewer call this walk makes
 * is refused, and the walk asserts the refusals leave the store unchanged.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/admin-privilege-v26.mjs
 *
 * Boots its own full-stack preview through e2e/witness-boot.mjs and stops it first in
 * the finally. Set CUBI_PREVIEW_URL to attach to a preview you already serve.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "admin-privilege-v26");
mkdirSync(outDir, { recursive: true });

const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11"];
const STAMP = Date.now().toString(36).toUpperCase();
const SHORT = STAMP.slice(-5).toLowerCase();
const ADMIN = "Project administrator";
const VIEWER = "Viewer";
const SEALED = "preview-rps-01";
const ADMIN_API = `/api/projects/${SEALED}/administration`;
const GRID_API = `${ADMIN_API}/categories`;
const DICT_API = `${ADMIN_API}/dictionaries`;
const PREFS_API = `${ADMIN_API}/preferences`;
const USERS_API = `${ADMIN_API}/users`;
const PROFILES_API = `${ADMIN_API}/security-profiles?scope=global`;
const TAB_CODES = [
  "baseline_type", "expense_category", "wbs_category", "document_type", "document_status",
  "risk_category", "notebook_topic", "unit_of_measure", "cost_category", "issue_type",
];
// workspace-desktop-shell.ts:919, the sentence the disabled row paints for a Viewer.
const ADMIN_REASON = "Requires the project administrator role";
// Help v26 p. 43, with the guide's own doubled words corrected for the shipped UI.
const PRIVILEGE_SENTENCE =
  "While all users can view these settings, a user must have the Add/Edit/Delete Categories global privilege to edit them.";
const PREFIX = `W${SHORT}`;
const SEEDED = [`${PREFIX}A`, `${PREFIX}B`];

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const reads = [];
const refusals = [];
// The panel's own traffic. `netWrites` is how the walk proves the Add it pressed sent a
// create under a key the client minted, and that the Viewer's read-only tab issued no
// write at all while it was painted and clicked. Harness probes carry X-CUBI-Witness and
// are tagged out of these lists, exactly as row 95 does.
const netWrites = [];
const netReads = [];
const inFlight = new Map();
// p. 43's Viewer never sees a modal; nothing in this walk should raise one either.
const dialogs = [];
// Every wait, with the beats it needed. The register quotes these instead of a sleep constant.
const waits = [];
// What the panel did between the walk's typing and its click, read off the live document.
const addNotes = [];
let eventSeq = 0;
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
  const file = `admin-privilege-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/* ------------------------------------------------------------------ *
 * Waiting on the application's clock
 * ------------------------------------------------------------------ */

/**
 * Poll an in-page predicate and book how long it took.
 *
 * A fixed sleep is the wrong instrument on this surface: the same boot served an
 * administration read in 708 ms and in 6 642 ms during the probes this harness came
 * from, and one probe mistook that spread for a hang. The walk therefore waits on the
 * page rather than on a constant, and every wait publishes its beat count so a slow
 * build shows up in the artifact instead of in a flake.
 */
async function poll(page, expression, label, { beats = 24, stepMs = 1000, required = true } = {}) {
  const startedAt = Date.now();
  for (let beat = 0; beat < beats; beat += 1) {
    const value = await page.evaluate(expression);
    if (value) {
      waits.push({ scenario: current, label, beats: beat + 1, ms: Date.now() - startedAt, outcome: "seen" });
      return value;
    }
    await sleep(stepMs);
  }
  waits.push({ scenario: current, label, beats, ms: Date.now() - startedAt, outcome: "absent" });
  if (required) throw new Error(`TIMEOUT: ${label} never painted within ${beats * stepMs}ms`);
  return null;
}

/* ------------------------------------------------------------------ *
 * The seams this row needs
 * ------------------------------------------------------------------ */

/** One fetch from inside the served page, so it carries the browser's own cookie. */
async function rest(page, method, path, body = null) {
  const answer = await page.evaluate(`(async () => {
    const headers = { "X-CUBI-Witness": "row96" };
    if (${body ? "true" : "false"}) headers["Content-Type"] = "application/json";
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)}, headers, credentials: "same-origin", redirect: "manual",
      body: ${body === null ? "undefined" : JSON.stringify(JSON.stringify(body))},
    });
    let json = null;
    try { json = await response.json(); } catch { json = null; }
    const row = (item) => item && ({
      entry_id: item.entry_id, label: item.label, sequence: item.sequence, revision: item.revision,
      contract_version: item.contract_version ?? null, parent_entry_id: item.parent_entry_id ?? null,
      attributes: item.attributes ?? null, updated_by: item.updated_by ?? null,
      reference_count: item.reference_count ?? null,
    });
    return {
      status: response.status,
      code: json?.code ?? null,
      keys: json && typeof json === "object" ? Object.keys(json) : null,
      contract_version: json?.contract_version ?? null,
      tabs: Array.isArray(json?.tabs) ? json.tabs.map((tab) => tab.code) : null,
      grid: json && Array.isArray(json.rows) ? {
        dictionary_code: json.dictionary_code ?? null, movable: json.movable ?? null,
        nestable: json.nestable ?? null, rows: json.rows.map(row),
      } : null,
      entry: typeof json?.entry_id === "string" ? row(json) : null,
      entries: Array.isArray(json?.entries) ? json.entries.map((item) => item.entry_id) : null,
      dictionary_codes: Array.isArray(json?.dictionary_codes) ? json.dictionary_codes : null,
      deleted: json?.deleted ?? null,
      preferences: typeof json?.wbs_category_name === "string" ? {
        code_separator: json.code_separator ?? null, wbs_category_name: json.wbs_category_name,
        revision: json.revision ?? null,
      } : null,
      can_edit_users: json?.can_edit_users ?? null,
      can_edit_security_profiles: json?.can_edit_security_profiles ?? null,
      effective_privileges: Array.isArray(json?.effective_privileges) ? json.effective_privileges : null,
      events: Array.isArray(json?.events) ? json.events.map((event) => ({
        entity_kind: event.entity_kind ?? null, entity_id: event.entity_id ?? null,
        action: event.action ?? null, actor_id: event.actor_id ?? null,
      })) : null,
    };
  })()`, { awaitPromise: true });
  (method === "GET" ? reads : refusals).push({ scenario: current, method, path, status: answer.status, code: answer.code });
  return answer;
}

/** The same call, plus the header the route checks before it will write anything. */
async function restKeyed(page, path, body, key) {
  const answer = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "Idempotency-Key": ${JSON.stringify(key)}, "X-CUBI-Witness": "row96" },
      body: ${JSON.stringify(JSON.stringify(body))} });
    let json = null; try { json = await response.json(); } catch { json = null; }
    return { status: response.status, code: json?.code ?? null, entry_id: json?.entry_id ?? null,
             revision: json?.revision ?? null, updated_by: json?.updated_by ?? null };
  })()`, { awaitPromise: true });
  refusals.push({ scenario: current, method: "POST", path, key: true, ...answer });
  return answer;
}

/** The signed-in identity, straight from the session route. */
function session(page) {
  return page.evaluate(`fetch("/api/session", { headers: { "X-CUBI-Witness": "row96" } })
    .then((response) => response.json()).then((json) => ({
      user_id: json?.user_id ?? null, roles: json?.roles ?? null, keys: Object.keys(json ?? {}),
    }))`, { awaitPromise: true });
}

/** Every menubar trigger the shell paints, with its label. */
function menuTriggers(page) {
  return page.evaluate(`(() => [...document.querySelectorAll("[data-desktop-menu]")].map((node) => ({
    id: node.getAttribute("data-desktop-menu"), disabled: !!node.disabled,
    visible: node.getClientRects().length > 0, text: (node.textContent || "").trim().slice(0, 20),
  })))()`);
}

/**
 * Open a top-level menu and read one row of it.
 *
 * The shell renders each menu's rows only when the menu is open, and a fly-out's rows
 * sit inside a `hidden` popup until its trigger is expanded. Reading the row after the
 * expansion is what lets this harness say "the Viewer's pointer can reach this command"
 * rather than "a dispatched click on an invisible node runs it".
 */
async function openMenu(page, menuId) {
  const clicked = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="${menuId}"]');
    if (!trigger || trigger.disabled) return false;
    trigger.click();
    return true;
  })()`);
  assert(clicked, `the ${menuId} menu trigger is missing or disabled`);
  await sleep(450);
}

async function expandSubmenu(page, submenuId) {
  const expanded = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-submenu-trigger="${submenuId}"]');
    if (!trigger) return "absent";
    trigger.click();
    const popup = document.querySelector('[data-desktop-submenu-popup="${submenuId}"]');
    return popup ? (popup.hidden ? "hidden" : "open") : "no popup";
  })()`);
  assert(expanded === "open", `the ${submenuId} fly-out did not open for a real click: ${expanded}`);
  await sleep(450);
}

/** The painted state of one menu row, by its `data-desktop-item` id. */
function menuRow(page, itemId) {
  return page.evaluate(`(() => {
    const node = document.querySelector('[data-desktop-item="${itemId}"]');
    if (!node) return null;
    const reason = node.querySelector(".cp-menubar-item-reason");
    return {
      found: true, tag: node.tagName.toLowerCase(),
      text: (node.textContent || "").replace(/\\s+/g, " ").trim(),
      label: (node.querySelector(".cp-menubar-item-label")?.textContent || "").trim(),
      disabled: !!node.disabled, ariaDisabled: node.getAttribute("aria-disabled"),
      hasReasonClass: node.classList.contains("is-disabled"),
      title: node.getAttribute("title"),
      reasonText: reason ? (reason.textContent || "").trim() : null,
      command: node.getAttribute("data-desktop-command"),
      visible: node.getClientRects().length > 0,
    };
  })()`);
}

function clickMenuRow(page, itemId) {
  return page.evaluate(`(() => {
    const node = document.querySelector('[data-desktop-item="${itemId}"]');
    if (!node) return "absent";
    node.click();
    return "clicked";
  })()`);
}

/** Every node that carries the administration command, however the shell rendered it. */
function commandCarriers(page, command) {
  return page.evaluate(`(() => [...document.querySelectorAll('[data-desktop-command="${command}"]')].map((node) => ({
    item: node.getAttribute("data-desktop-item"), disabled: !!node.disabled,
    ariaDisabled: node.getAttribute("aria-disabled"), title: node.getAttribute("title"),
    visible: node.getClientRects().length > 0,
    inside: node.closest("[data-desktop-submenu-popup]")?.getAttribute("data-desktop-submenu-popup") ?? node.parentElement?.className ?? null,
  })))()`);
}

/** What the Administration window holds right now: presence, landing tab, offered tabs. */
function windowState(page) {
  return page.evaluate(`(() => {
    const host = document.querySelector("[data-administration-page]");
    const body = document.querySelector("[data-administration-page] [data-admin-body]");
    const tabs = [...document.querySelectorAll("[data-administration-page] [data-admin-tab]")];
    return {
      host: Boolean(host),
      heading: (host?.querySelector("h1,h2,.cp-window-title")?.textContent || "").trim().slice(0, 40),
      busy: /Reading project administration/i.test(host?.textContent || ""),
      bodyTab: body?.dataset?.adminActiveTab ?? null,
      offered: tabs.map((tab) => tab.getAttribute("data-admin-tab")),
      selected: tabs.filter((tab) => tab.getAttribute("aria-selected") === "true").map((tab) => tab.getAttribute("data-admin-tab")),
    };
  })()`);
}

/**
 * The strip expression, in one place.
 *
 * The window answers its presence call before it answers its tabs: during the probes the
 * host node appeared while the page still read "Reading project administration…", and a
 * single read taken there sees an empty strip. So the walk waits on the strip itself, and
 * both identities wait on the same expression, which is what makes scenario 02's reading
 * (the administrator, opened through the role-gated door) the reference for scenario 08's
 * (the Viewer, inside the window it inherited and had to activate). Row 97 moved the second
 * half here out of scenario 07, where the door used to open this window for the Viewer.
 */
const STRIP_EXPR = `(() => {
  const body = document.querySelector("[data-administration-page] [data-admin-body]");
  const tabs = [...document.querySelectorAll("[data-administration-page] [data-admin-tab]")];
  if (!body || !tabs.length) return null;
  return {
    bodyTab: body.dataset.adminActiveTab ?? null,
    offered: tabs.map((tab) => tab.getAttribute("data-admin-tab")),
    selected: tabs.filter((tab) => tab.getAttribute("aria-selected") === "true").map((tab) => tab.getAttribute("data-admin-tab")),
  };
})()`;

/**
 * The shell's own window strip: which windows are open and which can be closed.
 *
 * The list is kept per project in browser storage (main.ts:1218 `getOpenWindows`), so it survives a
 * persona switch inside one tab: the Viewer inherits whatever the administrator left open. The shell
 * also refuses a close control while a single window is open (:2418 `closable = length > 1`), so the
 * walk asks rather than assumes.
 */
function windowTabs(page) {
  return page.evaluate(`(() => {
    const tabs = [...document.querySelectorAll("[data-window-tab]")];
    const closers = [...document.querySelectorAll("[data-window-close]")].map((node) => node.getAttribute("data-window-close"));
    return {
      keys: tabs.map((tab) => tab.getAttribute("data-window-tab")),
      closable: tabs.map((tab) => closers.includes(tab.getAttribute("data-window-tab"))),
      selected: tabs.filter((tab) => tab.getAttribute("aria-selected") === "true").map((tab) => tab.getAttribute("data-window-tab")),
    };
  })()`);
}

/** How many administration pages the served document holds - a count, so a duplicate shows up. */
function hostCount(page) {
  return page.evaluate(`document.querySelectorAll("[data-administration-page]").length`);
}

/** Close the administration window through the shell's own tab control, and report what it allowed. */
async function closeAdministrationWindow(page) {
  const before = await windowTabs(page);
  const index = before.keys.indexOf("administration");
  if (index < 0) return { result: "no window", before };
  if (!before.closable[index]) return { result: "no close control", before };
  const clicked = await page.evaluate(`(() => {
    const node = document.querySelector('[data-window-close="administration"]');
    if (!node) return false;
    node.click();
    return true;
  })()`);
  if (!clicked) return { result: "control vanished", before };
  const gone = await poll(page, `(() => {
    const tabs = [...document.querySelectorAll("[data-window-tab]")].map((tab) => tab.getAttribute("data-window-tab"));
    return !tabs.includes("administration") && !document.querySelector("[data-administration-page]");
  })()`, "the administration window after the tab close", { beats: 10 });
  return { result: gone ? "closed" : "close left the page", before, after: await windowTabs(page) };
}

/**
 * The Categories tab, painted.
 *
 * One expression, both identities: the strip, the grid, the rows with their control
 * cells, and every write affordance the tab renders for an allowed writer. Scenario 03
 * reads it as the administrator (the reference) and scenario 08 as the Viewer (the
 * subject), so the asymmetry this row certifies is one expression answered twice.
 */
function categoriesPanel(page) {
  return page.evaluate(`(() => {
    const txt = (node) => node ? (node.textContent || "").replace(/\\s+/g, " ").trim() : null;
    const shape = (node) => node ? { found: true, disabled: !!node.disabled, readOnly: !!node.readOnly,
      visible: node.getClientRects().length > 0, text: txt(node).slice(0, 70) } : { found: false };
    const rows = [...document.querySelectorAll("[data-admin-cat-row]")];
    const form = document.querySelector("[data-admin-cat-form]");
    const readonly = document.querySelector("[data-admin-category-readonly]");
    return {
      bodyTab: document.querySelector("[data-administration-page] [data-admin-body]")?.dataset?.adminActiveTab ?? null,
      strip: [...document.querySelectorAll("[data-admin-cat-tab]")].map((tab) => ({
        code: tab.getAttribute("data-admin-cat-tab"), selected: tab.getAttribute("aria-selected") === "true",
      })),
      grid: Boolean(document.querySelector("[data-admin-category-grid]")),
      empty: txt(document.querySelector("[data-admin-category-empty]")),
      error: txt(document.querySelector("[data-admin-category-error]")),
      count: txt(document.querySelector("[data-admin-cat-count]")),
      rows: rows.map((row) => ({
        entry: row.getAttribute("data-entry"), revision: row.getAttribute("data-revision"),
        label: txt(row.querySelector("td:nth-child(2)")),
        rename: Boolean(row.querySelector("[data-admin-cat-edit]")),
        deletable: Boolean(row.querySelector("[data-admin-cat-delete]")),
        moves: [...row.querySelectorAll("[data-admin-cat-move]")].map((button) => button.getAttribute("data-admin-cat-move")),
        boxes: [...row.querySelectorAll("[data-admin-cat-attr]")].map((box) => box.disabled),
      })),
      form: shape(form),
      formFields: form ? [...form.querySelectorAll("input")].map((input) => input.name) : [],
      wbsForm: Boolean(document.querySelector("[data-admin-wbs-form]")),
      search: shape(document.querySelector('[name="admin-cat-search"]')),
      confirm: Boolean(document.querySelector("[data-admin-cat-confirm]")),
      readonlyNotice: readonly ? txt(readonly) : null,
      notices: [...document.querySelectorAll("[data-administration-page] .cp-register-notice")].map(txt),
      notice: txt(document.querySelector("[data-admin-notice]")),
      noticeState: document.querySelector("[data-admin-notice]")?.dataset?.state ?? null,
    };
  })()`);
}

async function pickCategoryTab(page, code) {
  const clicked = await page.evaluate(`(() => {
    const tab = document.querySelector('[data-admin-cat-tab="${code}"]');
    if (!tab) return false;
    tab.click();
    return true;
  })()`);
  assert(clicked, `the categories strip never offered ${code}: ${(await categoriesPanel(page)).strip.map((tab) => tab.code).join(",")}`);
  await sleep(1200);
}

async function openCategoriesTab(page) {
  // The window answers its presence before it answers its tabs (see STRIP_EXPR), so the click waits
  // for the tab itself. Scenario 11 learned this the hard way: it polled the host, then clicked a
  // categories tab that the loading page had not painted yet.
  await poll(page, `Boolean(document.querySelector('[data-admin-tab="categories"]'))`, "the categories tab in the window's strip");
  const clicked = await page.evaluate(`(() => {
    const tab = document.querySelector('[data-admin-tab="categories"]');
    if (!tab) return false;
    tab.click();
    return true;
  })()`);
  assert(clicked, `the window never offered the categories tab: ${JSON.stringify((await windowState(page)).offered)}`);
  await poll(page, `Boolean(document.querySelector("[data-admin-cat-tab]"))`, "the category strip after the tab click");
  const panel = await categoriesPanel(page);
  return { bodyTab: panel.bodyTab, strip: panel.strip.map((tab) => tab.code) };
}

/** The panel's own Add, used by the administrator persona to seed what the Viewer reads. */
async function addValue(page, entryId, label) {
  const mark = netWrites.length;
  // Record every submit the document answers, so a silent Add can name the element that took
  // the click instead of only reporting that no request went out. The click is read in the
  // bubble phase at the document, which is above the panel's own listener, so a handler that
  // swallows it shows up as `prevented: true` rather than as a missing request.
  await page.evaluate(`(() => {
    if (window.__row96Submits) return;
    window.__row96Submits = [];
    window.__row96Clicks = [];
    document.addEventListener("submit", (event) => {
      window.__row96Submits.push([...event.target.attributes].map((a) => a.name).join("|"));
    }, true);
    document.addEventListener("click", (event) => {
      const node = event.target;
      window.__row96Clicks.push({
        kind: node.tagName === "BUTTON" ? "button" : node.tagName,
        prevented: event.defaultPrevented,
        submit: node.type ?? null,
      });
    });
    // The document is not the last stop: window answers after it, so this pair reads whether
    // a handler registered above the panel swallowed the click on its way out.
    window.addEventListener("click", (event) => {
      window.__row96Clicks.push({ last: true, prevented: event.defaultPrevented });
    });
  })()`);
  const typed = await page.evaluate(`(() => {
    const form = document.querySelector("[data-admin-cat-form]");
    if (!form) return "no form";
    const fields = [["admin-cat-entry-id", ${JSON.stringify(entryId)}], ["admin-cat-label", ${JSON.stringify(label)}]];
    for (const [name, value] of fields) {
      const input = form.querySelector('[name="' + name + '"]');
      if (!input || input.disabled || input.readOnly) return "unwritable:" + name;
      input.value = value;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }
    // The press lands on the live form, read back after the typing rather than on the node the
    // typing started on: the panel repaints itself as a field answers.
    const live = document.querySelector("[data-admin-cat-form]");
    if (!live) return "form replaced";
    const submit = live.querySelector("button[type=submit]");
    if (!submit || submit.disabled) return "unwritable:submit";
    const rebuilt = live !== form || !submit.isConnected;
    // Press it the way the operator does, and let the recorder say whether that answer came back:
    // the submit event is dispatched synchronously inside click(), so its absence is measurable on
    // the spot. When a rebuild eats the button's activation step the form's own requestSubmit runs
    // the same handler, and the walk books which of the two carried the Add.
    const before = (window.__row96Submits || []).length;
    submit.click();
    if ((window.__row96Submits || []).length > before) return rebuilt ? "pressed:button:rebuilt" : "pressed:button";
    live.requestSubmit();
    return rebuilt ? "pressed:form:rebuilt" : "pressed:form";
  })()`);
  assert(String(typed).startsWith("pressed"), `the administrator's Add could not run: ${typed}`);
  addNotes.push({ entryId, typed });
  // Wait for this Add's own create on the wire before reading anything off the page: the panel
  // paints "Category value saved." only after the POST answers, and the row it renders can still
  // be the previous save's answer, so a notice alone says nothing about which value it confirms.
  await awaitWrite(mark + 1, `the create for ${entryId} on the wire`, () => addDiagnosis(page));
  await poll(page, `(() => {
    const node = document.querySelector("[data-admin-notice]");
    return node?.dataset?.state === "ok" && /saved/i.test(node.textContent || "");
  })()`, `the saved notice for ${entryId}`);
  // The notice is painted before the handler's own grid reload answers, so wait for the
  // row on the page rather than for a sleep (the collapse row 95 found and booked).
  await poll(page, `(() => [...document.querySelectorAll("[data-admin-cat-row]")]
    .some((row) => row.getAttribute("data-entry") === ${JSON.stringify(entryId)}))`, `the painted row ${entryId}`);
  return mark;
}

/** Wait until the panel's own write reached the wire, booked like every other wait. */
async function awaitWrite(target, label, diagnose) {
  const startedAt = Date.now();
  const beats = 40;
  for (let beat = 0; beat < beats; beat += 1) {
    if (netWrites.length >= target) {
      waits.push({ scenario: current, label, beats: beat + 1, ms: Date.now() - startedAt, outcome: "seen" });
      return true;
    }
    await sleep(250);
  }
  waits.push({ scenario: current, label, beats, ms: Date.now() - startedAt, outcome: "absent" });
  // A pressed Add can go silent for four different reasons - no form, a second window, a
  // submit that lands on another element, or the handler's own early returns on `busy` and
  // `categoryCode` - and the wire alone cannot tell them apart, so the page reads them out.
  const why = diagnose ? ` page read ${JSON.stringify(await diagnose())}` : "";
  throw new Error(`TIMEOUT: ${label} never reached the wire${why}`);
}

/** What the served page says about itself when an Add produced no request at all. */
async function addDiagnosis(page) {
  return page.evaluate(`(() => {
    const hosts = [...document.querySelectorAll("[data-administration-page]")];
    const forms = [...document.querySelectorAll("[data-admin-cat-form]")];
    const form = forms[0];
    const submit = form?.querySelector("button[type=submit]");
    const ancestors = [];
    for (let node = form?.parentElement; node; node = node.parentElement) {
      if (node.tagName === "FORM") ancestors.push([...node.attributes].map((a) => a.name).join("|"));
    }
    return {
      hosts: hosts.length,
      hostsWithForm: hosts.filter((host) => host.querySelector("[data-admin-cat-form]")).length,
      forms: forms.length,
      formAttrs: form ? [...form.attributes].map((a) => a.name) : null,
      submitFound: Boolean(submit),
      submitOwnsForm: Boolean(submit && submit.form === form),
      submitConnected: Boolean(submit?.isConnected),
      // A submit button whose click answers nothing is either a click someone prevented or a
      // form that failed constraint validation, and both read straight off the element.
      valid: typeof form?.checkValidity === "function" ? form.checkValidity() : null,
      invalid: form ? [...form.elements].filter((el) => el.willValidate && !el.checkValidity())
        .map((el) => el.name + ":" + el.validationMessage) : null,
      clicks: window.__row96Clicks ?? null,
      ancestorForms: ancestors,
      entryValue: form?.querySelector('[name="admin-cat-entry-id"]')?.value ?? null,
      submits: window.__row96Submits ?? null,
      notice: document.querySelector("[data-admin-notice]")?.textContent?.trim() ?? null,
      readonlyNotice: document.querySelector("[data-admin-category-readonly]")?.textContent?.trim() ?? null,
    };
  })()`);
}

/** The panel's own Delete, including the inline Yes it raises when a value is in use. */
async function deleteValue(page, entryId) {
  const mark = netWrites.length;
  const clicked = await page.evaluate(`(() => {
    const row = [...document.querySelectorAll("[data-admin-cat-row]")].find((item) => item.getAttribute("data-entry") === ${JSON.stringify(entryId)});
    const button = row?.querySelector("[data-admin-cat-delete]");
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `the administrator's grid offered no Delete for ${entryId}`);
  // An unused value deletes on the first click; only the two cases Help flags (p. 49
  // children, p. 51 in use) raise the inline Yes, which the click above may or may not have
  // painted by now, so the walk presses it only if it is there.
  await sleep(900);
  const confirmed = await page.evaluate(`(() => {
    const yes = document.querySelector('[data-admin-cat-confirm="yes"]');
    if (yes) yes.click();
    return Boolean(yes);
  })()`);
  // The row can leave the painted grid for a reason that has nothing to do with the store - a
  // repaint while a read is in flight paints an empty body - so the claim this walk makes about
  // its own cleanup is read off the wire first.
  await awaitWrite(mark + 1, `the delete for ${entryId} on the wire`, () => deleteDiagnosis(page));
  await poll(page, `(() => ![...document.querySelectorAll("[data-admin-cat-row]")]
    .some((row) => row.getAttribute("data-entry") === ${JSON.stringify(entryId)}))`, `${entryId} left the painted grid`);
  return { mark, confirmed };
}

/** What the panel reads as when a Delete the walk pressed produced no request. */
async function deleteDiagnosis(page) {
  return page.evaluate(`(() => {
    const rows = [...document.querySelectorAll("[data-admin-cat-row]")];
    const form = document.querySelector("[data-admin-cat-form]");
    return {
      hosts: document.querySelectorAll("[data-administration-page]").length,
      painted: rows.map((row) => row.getAttribute("data-entry")),
      confirmYes: Boolean(document.querySelector('[data-admin-cat-confirm="yes"]')),
      // The shipped markup disables the Add button while the panel holds busy, so this reads the
      // same flag the handlers check, off the page rather than out of a closure.
      busy: form ? form.querySelector("button[type=submit]")?.disabled === true : null,
      notice: document.querySelector("[data-admin-notice]")?.textContent?.trim() ?? null,
    };
  })()`);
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
  const pin = await pinLanguage(page, "en");
  await sleep(900);
  return pin;
}

async function pinLanguage(page, locale) {
  const startedAt = Date.now();
  const refusals_ = [];
  for (let attempt = 0; attempt < 24; attempt += 1) {
    try {
      await pinWorkspaceLanguage(page, locale);
      return { attempts: attempt, ms: Date.now() - startedAt, lastRefusal: refusals_.slice(-1)[0] ?? null };
    } catch (error) {
      refusals_.push(String(error && error.message ? error.message : error).slice(0, 120));
      await sleep(500);
    }
  }
  throw new Error(`pinLanguage(${locale}): the rail refused the locale for 12s: ${refusals_.slice(-1)[0]}`);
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

  const chrome = await launchChrome();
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
    const lower = Object.fromEntries(Object.keys(headers).map((name) => [name.toLowerCase(), headers[name]]));
    inFlight.set(params.requestId, {
      method: request.method ?? "?",
      path: url.replace(baseUrl, "").split("?")[0],
      scenario: current,
      witness: lower["x-cubi-witness"] !== undefined,
      idempotencyKey: lower["idempotency-key"] ?? null,
      bodyBytes: typeof request.postData === "string" ? request.postData.length : 0,
    });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    const status = params.response?.status ?? 0;
    const seen = inFlight.get(params.requestId);
    if (seen && !seen.witness) {
      const seq = (eventSeq += 1);
      if (seen.method === "GET") netReads.push({ ...seen, status, seq });
      if (seen.method !== "GET" && seen.method !== "HEAD") netWrites.push({ ...seen, status, seq });
    }
    if (seen && seen.method !== "GET") inFlight.delete(params.requestId);
    if (!url.includes("/api/") || status < 400) return;
    apiFailures.push({
      scenario: seen?.scenario ?? current, status,
      method: seen?.method ?? "?", url: url.replace(baseUrl, "").split("?")[0],
      witness: seen?.witness === true,
    });
  });
  page.cdp.on("Network.loadingFailed", (params) => {
    inFlight.delete(params.requestId);
  });

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
    const created = [];

    report = {
      contract: "cubi-admin-privilege-v26.v1",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      personas: { writer: ADMIN, subject: VIEWER, project: SEALED },
      helpAuthority: {
        sentence: 'p. 43, verbatim: "While all users can view these settings, a user must have the have Add/Edit/Delete Categories global privilege to edit them." (the doubled words are the guide\'s)',
        shippedSentence: "the served notice this row adds, identical but for the guide's stutter",
        boxes: "p. 61 global.add_edit_delete_categories (administration_api.py:96) and p. 66 global.edit_admin_preferences",
        doors: 'p. 43 "Choose Admin, Admin Categories"; the shell routed org.dictionaries (:1949, gated) and edit.assign.activity-codes (:1515, ungated) to one command until row 97 moved the second to its own twin tools.activity-codes (engineering p. 48 assign row, pages.txt:2948-2952 and :4180-4182)',
        enforcement: "the window's own writes are route-checked (403 ADMIN_PERMISSION_DENIED in tests/test_admin_privilege_v26_wire.py) and the panel withholds every edit control from a session the role does not admit (workspace-administration.ts canAdmin); the menu reason is navigation, not the boundary",
        silentOn: "no statement that the Viewer may open the window at all, no read-only banner in the shipped page before this row, no privilege flag in any administration read",
      },
      apiFailures,
      exceptions,
      consoleErrors,
      nativeDialogs: dialogs,
    };

    /* ---------------- the administrator, as the reference ---------------- */

    await scenario("01", "the administrator's menubar carries the Admin menu and its row is open", async () => {
      const pin = await loginAs(page, ADMIN);
      const sessionInfo = await session(page);
      const triggers = await menuTriggers(page);
      assert(sessionInfo.user_id === "preview-admin", `the administrator persona is ${JSON.stringify(sessionInfo)}`);
      assert(triggers.some((trigger) => trigger.id === "administration"), `no Admin trigger: ${triggers.map((trigger) => trigger.id).join(",")}`);
      await openMenu(page, "organization");
      const row = await menuRow(page, "org.dictionaries");
      assert(row, "Organization > Dictionaries… is missing from the served menu");
      assert(row.disabled === false, `the administrator's own door is disabled: ${JSON.stringify(row)}`);
      assert(row.reasonText === null, `the administrator is told a reason: ${JSON.stringify(row.reasonText)}`);
      assert(row.title === null, `the administrator's row carries a title: ${JSON.stringify(row.title)}`);
      const carriers = await commandCarriers(page, "admin.dictionaries");
      await capture(page, "01-administrator-doors");
      return {
        session: sessionInfo, pin, triggers: triggers.map((trigger) => trigger.id),
        orgRow: { label: row.label, command: row.command, visible: row.visible },
        commandCarriers: carriers,
      };
    });

    await scenario("02", "that door opens the window on the tab the menu names", async () => {
      await clickMenuRow(page, "org.dictionaries");
      const startedAt = Date.now();
      await poll(page, `Boolean(document.querySelector("[data-administration-page]"))`, "the administration window as the administrator");
      const paintedMs = Date.now() - startedAt;
      const landed = await poll(page, STRIP_EXPR, "the window's own tab strip as the administrator");
      assert(landed.offered.includes("categories"), `the window offers no categories tab: ${landed.offered.join(",")}`);
      const opened = await openCategoriesTab(page);
      assert(opened.strip.length === TAB_CODES.length, `the strip offered ${opened.strip.length} categories: ${opened.strip.join(",")}`);
      assert(opened.strip.join(",") === TAB_CODES.join(","), opened.strip.join(","));
      assert(dialogs.length === 0, `opening the window raised a modal: ${JSON.stringify(dialogs)}`);
      await capture(page, "02-administrator-window");
      return { paintedMs, landedOn: landed.bodyTab, offeredCount: landed.offered.length, offered: landed.offered, strip: opened.strip };
    });

    await scenario("03", "the Categories tab paints its write controls for that identity", async () => {
      await pickCategoryTab(page, "baseline_type");
      const panel = await categoriesPanel(page);
      assert(!panel.error, `the tab collapsed to its own failure notice: ${JSON.stringify(panel.error)}`);
      assert(panel.form.found, "the administrator sees no Add form on the Categories tab");
      assert(panel.formFields.includes("admin-cat-entry-id") && panel.formFields.includes("admin-cat-label"),
        `the Add form's fields read ${panel.formFields.join(",")}`);
      assert(panel.search.found, "the search box is missing");
      assert(panel.readonlyNotice === null, "the privilege notice is painted for a writer, which would be wrong twice over");
      assert(panel.rows.every((row) => row.rename && row.deletable), `a seeded row carries no write control: ${JSON.stringify(panel.rows)}`);
      await capture(page, "03-administrator-write-controls");
      return {
        rows: panel.rows.length, form: panel.form, footerNotices: panel.notices.length,
        empty: panel.empty, count: panel.count,
      };
    });

    await scenario("04", "the panel's own Add stores two values, each under a key the client minted", async () => {
      const labels = [`${PREFIX} alpha`, `${PREFIX} beta`];
      const marks = [];
      for (const [index, entryId] of SEEDED.entries()) marks.push(await addValue(page, entryId, labels[index]));
      // Both creates answered 200 and both rows painted; the tab now has to keep them. The panel
      // reloads after each save, and the two answers can arrive in either order - the walk waits on
      // the settled count rather than on a sleep, and scenario 04 fails if a stale answer repaints.
      const settledGrid = await poll(page, `(() => {
        const count = document.querySelector("[data-admin-cat-count]");
        return /^2 values/.test((count?.textContent || "").trim());
      })()`, "the count strip over both seeded values");
      assert(settledGrid, "the count strip never read the two seeded values");
      const panel = await categoriesPanel(page);
      assert(panel.rows.map((row) => row.entry).join(",") === SEEDED.join(","), `the grid reads ${JSON.stringify(panel.rows.map((row) => row.entry))}`);
      assert(panel.rows.every((row) => row.revision === "1"), `a fresh value answers revision ${panel.rows.map((row) => row.revision).join(",")}`);
      const creates = netWrites.filter((entry, index) => index >= marks[0] && entry.path === DICT_API);
      assert(creates.length === 2, `the panel issued ${creates.length} create requests for two Adds`);
      assert(creates.every((entry) => typeof entry.idempotencyKey === "string" && entry.idempotencyKey.length > 0),
        `a create went out without a key: ${JSON.stringify(creates.map((entry) => entry.idempotencyKey))}`);
      assert(creates.every((entry) => entry.status === 200), `a create did not land: ${JSON.stringify(creates.map((entry) => entry.status))}`);
      created.push(...SEEDED.map((entryId) => `baseline_type/${entryId}`));
      // The key is checked for an allowed writer, which is what makes the Viewer's keyed
      // 403 an answer about the privilege rather than about a missing header.
      const keyless = await rest(page, "POST", DICT_API, {
        dictionary_code: "baseline_type", entry_id: `${PREFIX}K`, label: `${PREFIX} keyless`, sequence: 940, is_active: true,
      });
      assert(keyless.status === 400 && keyless.code === "ADMIN_IDEMPOTENCY_KEY_REQUIRED",
        `the administrator's keyless create answered ${keyless.status} ${keyless.code}`);
      const stillThere = await rest(page, "GET", `${GRID_API}/baseline_type`);
      assert(!(stillThere.grid?.rows ?? []).some((row) => row.entry_id === `${PREFIX}K`), "the refused keyless create stored a row");
      await capture(page, "04-seeded-values");
      return {
        addNotes: addNotes.slice(),
        rows: panel.rows.map((row) => ({ entry: row.entry, revision: row.revision, rename: row.rename, moves: row.moves })),
        panelCreates: creates.map((entry) => ({ method: entry.method, status: entry.status, key: entry.idempotencyKey, bodyBytes: entry.bodyBytes })),
        keylessAsAdmin: { status: keyless.status, code: keyless.code },
      };
    });

    /* ---------------- the Viewer, the identity p. 43 is about ---------------- */

    await scenario("05", "the Viewer's menubar has no Admin menu, and the administrator's window is a browser holding, not a grant", async () => {
      const adminTabs = await windowTabs(page);
      const pin = await loginAs(page, VIEWER);
      const sessionInfo = await session(page);
      const triggers = await menuTriggers(page);
      assert(sessionInfo.user_id === "preview-viewer", `the Viewer persona is ${JSON.stringify(sessionInfo)}`);
      assert(Array.isArray(sessionInfo.roles) && sessionInfo.roles.join(",") === "viewer", `the session claims more than a view: ${JSON.stringify(sessionInfo.roles)}`);
      assert(!triggers.some((trigger) => trigger.id === "administration"), `the Viewer is offered an Admin menu: ${triggers.map((trigger) => trigger.id).join(",")}`);
      assert(!triggers.some((trigger) => trigger.disabled), `the Viewer's menubar carries a disabled trigger: ${JSON.stringify(triggers)}`);
      // The open Windows list is kept per project in this browser (main.ts:1218), so the window the
      // administrator opened can survive the persona switch. Booked as a reading, then closed: the
      // walk must measure what a Viewer who walks in clean sees, and scenarios 06-07 depend on it -
      // 07 asserts the repaired door paints nothing at all. Scenario 08 rebuilds the holding on
      // purpose, because after row 97 the inheritance is the Viewer's only path into the window.
      const survived = await poll(page, `Boolean(document.querySelector("[data-administration-page]"))`,
        "an inherited administration window", { beats: 6, required: false });
      const close = survived ? await closeAdministrationWindow(page) : { result: "nothing inherited" };
      const settled = await windowState(page);
      assert(!settled.host, `the window is still painted for the Viewer after ${JSON.stringify(close.result)}`);
      await capture(page, "05-viewer-menubar");
      return {
        session: sessionInfo, pin, triggers: triggers.map((trigger) => trigger.id),
        adminWindows: adminTabs.keys, inheritedWindow: survived === true, close, viewerWindows: (await windowTabs(page)).keys,
      };
    });

    await scenario("06", "Organization > Dictionaries… is disabled, says why, and opens nothing", async () => {
      await openMenu(page, "organization");
      const row = await menuRow(page, "org.dictionaries");
      assert(row, "Organization > Dictionaries… is missing from the Viewer's menu");
      assert(row.disabled === true, "the Viewer's door is enabled here, which scenario 07 would then not be the only one");
      assert(row.ariaDisabled === "true", `aria-disabled reads ${JSON.stringify(row.ariaDisabled)}`);
      assert(row.hasReasonClass, "the disabled row does not carry the shell's is-disabled class");
      assert(row.title === ADMIN_REASON, `the title reads ${JSON.stringify(row.title)}`);
      assert(row.reasonText === ADMIN_REASON, `the row paints ${JSON.stringify(row.reasonText)}`);
      assert(row.text.includes(row.label) && row.text.includes(ADMIN_REASON), `the row reads ${JSON.stringify(row.text)}`);
      // Change-invariance, not absence. Scenario 05 shows the window list is a browser holding, so
      // "no window" is only meaningful relative to what was open a moment ago. Three things must not
      // move across the click: the shell's window strip, how many administration pages are painted,
      // and the wire - a disabled row that opens nothing must also ask the server for nothing.
      const before = await windowTabs(page);
      const hostsBefore = await hostCount(page);
      const writesBefore = netWrites.length;
      await clickMenuRow(page, "org.dictionaries");
      const stirred = await poll(page, `(() => {
        const tabs = [...document.querySelectorAll("[data-window-tab]")].map((tab) => tab.getAttribute("data-window-tab"));
        return tabs.join(",") !== ${JSON.stringify(before.keys.join(","))} ||
          document.querySelectorAll("[data-administration-page]").length !== ${hostsBefore};
      })()`, "the window strip or the painted pages to change after the disabled row", { beats: 8, required: false });
      assert(stirred === null, "the disabled row opened the administration window after all");
      const after = await windowTabs(page);
      assert(after.keys.join(",") === before.keys.join(","), `the click changed the window strip from ${JSON.stringify(before.keys)} to ${JSON.stringify(after.keys)}`);
      assert(await hostCount(page) === hostsBefore, `the click changed the painted administration pages from ${hostsBefore}`);
      assert(netWrites.length === writesBefore, `the disabled row issued ${netWrites.length - writesBefore} write request(s): ${JSON.stringify(netWrites.slice(writesBefore))}`);
      // What the Viewer's reads answer, from the same session the menu just refused.
      const tabs = await rest(page, "GET", GRID_API);
      const prefs = await rest(page, "GET", PREFS_API);
      const users = await rest(page, "GET", USERS_API);
      const profiles = await rest(page, "GET", PROFILES_API);
      assert(tabs.status === 200 && tabs.contract_version === "p6-administration-api.v1", `the tabs read answered ${tabs.status} ${tabs.code}`);
      assert(tabs.tabs?.join(",") === TAB_CODES.join(","), `the tabs route offers ${JSON.stringify(tabs.tabs)}`);
      assert(prefs.status === 200, `the preferences read answered ${prefs.status} ${prefs.code}`);
      assert(users.status === 200 && users.can_edit_users === false, `the users read answers ${users.status} with can_edit_users ${JSON.stringify(users.can_edit_users)}`);
      assert(profiles.status === 200 && profiles.can_edit_security_profiles === false, `the profiles read answers ${profiles.status} with ${JSON.stringify(profiles.can_edit_security_profiles)}`);
      await capture(page, "06-viewer-disabled-door");
      return {
        row: { label: row.label, disabled: row.disabled, title: row.title, reasonText: row.reasonText, visible: row.visible },
        windows: { before: before.keys, after: after.keys, hostsBefore, hostsAfter: await hostCount(page), writes: netWrites.length - writesBefore },
        reads: [tabs, prefs, users, profiles].map((answer) => ({ status: answer.status, keys: answer.keys?.length ?? null })),
        flags: { can_edit_users: users.can_edit_users, can_edit_security_profiles: profiles.can_edit_security_profiles, effective_privileges: profiles.effective_privileges },
      };
    });

    await scenario("07", "Edit > Assign > Activity Codes runs its own twin, and the window stays shut", async () => {
      /* Row 97's repair, read from the Viewer's side of the same fly-out row 96 booked as the
         fourth door. Help's Assign Toolbar row (printed p. 48) is the *assign* command with the
         window column `Activities` - "all of the icons on this toolbar are enabled when the
         Activities window is active" (pages.txt:4180-4182) - and CUBI's twin is
         tools.activity-codes, the Activity Details Codes tab (help-toolbar-parity.tsv:18). The
         administration window is Help's Enterprise ▸ Activity Codes (printed p. 50), which the
         Organization menu gates on the role. So this scenario measures three things: the row runs
         its own command, it addresses a row the way its siblings do, and no press of it paints
         [data-administration-page] for the Viewer any more. */
      const hostsBefore = await hostCount(page);
      const writesBefore = netWrites.length;
      await openMenu(page, "edit");
      await expandSubmenu(page, "edit.assign");
      const bare = await menuRow(page, "edit.assign.activity-codes");
      assert(bare, "the Assign fly-out has no Activity Codes row for the Viewer");
      assert(bare.command === "tools.activity-codes", `the row carries command ${JSON.stringify(bare.command)}`);
      assert(bare.disabled === true, `the door is live with no row addressed: ${JSON.stringify(bare)}`);
      assert(/Select an activity/.test(bare.reasonText ?? ""), `the gated door states ${JSON.stringify(bare.reasonText)}`);
      await clickMenuRow(page, "edit.assign.activity-codes");
      const stirred = await poll(page, `Boolean(document.querySelector("[data-administration-page]"))`,
        "an administration page from the gated door", { beats: 6, required: false });
      assert(stirred === null, "pressing the gated door painted the administration window after all");
      const bareTabs = await windowTabs(page);
      assert(!bareTabs.keys.includes("administration"), `the door opened a window anyway: ${JSON.stringify(bareTabs.keys)}`);
      assert(await hostCount(page) === hostsBefore, `the press changed the painted pages from ${hostsBefore}`);
      assert(netWrites.length === writesBefore, `the door issued ${netWrites.length - writesBefore} write request(s): ${JSON.stringify(netWrites.slice(writesBefore))}`);
      // Address a row, which is the condition the guide itself names, and press the same row again.
      const picked = await page.evaluate(`(() => {
        const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id]");
        return row ? row.getAttribute("data-activity-id") : null;
      })()`);
      assert(picked, "the Viewer's grid painted no activity row to address");
      await page.click(`#cp-activity-grid tbody tr[data-activity-id="${picked}"]`);
      await poll(page, `(() => {
        const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="${picked}"]');
        return row ? (row.getAttribute("data-selected") || row.className.includes("is-selected") || row.getAttribute("aria-selected")) : null;
      })()`, "the grid marking the row addressed", { beats: 10, required: false });
      await openMenu(page, "edit");
      await expandSubmenu(page, "edit.assign");
      const armed = await menuRow(page, "edit.assign.activity-codes");
      assert(armed, "the fly-out lost its Activity Codes row once a row was addressed");
      assert(armed.disabled === false, `a addressed row still gates the door: ${JSON.stringify(armed)}`);
      assert(armed.reasonText === null && armed.title === null, `the live row states a reason: ${JSON.stringify([armed.reasonText, armed.title])}`);
      await clickMenuRow(page, "edit.assign.activity-codes");
      const tab = await poll(page, `(() => {
        const node = document.querySelector('[data-detail-tab="codes"]');
        return node && node.getAttribute("aria-selected") === "true" ? (node.textContent || "").trim() : null;
      })()`, "the Codes tab becoming the selected Activity Details tab");
      assert(tab, "the door never ran its own twin: the Codes tab is not selected");
      const codesPanel = await poll(page, `(() => {
        const panel = document.querySelector('[data-detail-panel="codes"]');
        if (!panel || panel.hidden) return null;
        const grid = panel.querySelector(".cp-detail-table");
        const bar = panel.querySelector(".cp-detail-actions");
        const assign = bar ? [...bar.querySelectorAll("button")].find((b) => /^Assign/.test((b.textContent || "").trim())) : null;
        return {
          table: Boolean(grid),
          rows: grid ? grid.querySelectorAll("tbody tr").length : 0,
          assignFound: Boolean(assign),
          assignDisabled: assign ? assign.disabled === true : null,
          assignTitle: assign ? assign.getAttribute("title") : null,
          form: Boolean(panel.querySelector('[data-details-form="codes"], [data-details-form="code-definition"]')),
        };
      })()`, "the Codes tab's own panel");
      assert(await hostCount(page) === hostsBefore, `the repaired door painted ${await hostCount(page)} administration pages, expected ${hostsBefore}`);
      assert(!(await windowTabs(page)).keys.includes("administration"), "the repaired door opened the administration window");
      assert(netWrites.length === writesBefore, `the door issued ${netWrites.length - writesBefore} write request(s) on its way to the tab: ${JSON.stringify(netWrites.slice(writesBefore))}`);
      // The write half stays refused where it was refused before: the tab offers the Viewer a
      // disabled Assign with its own sentence, and no form.
      assert(codesPanel.assignFound, "the Codes tab lost the control that names its own limit");
      assert(codesPanel.assignDisabled === true, `the Viewer is offered a live Assign: ${JSON.stringify(codesPanel)}`);
      assert(!codesPanel.form, `the Viewer is offered a code form: ${JSON.stringify(codesPanel)}`);
      await capture(page, "07-viewer-assign-door-repaired");
      return {
        bare: { command: bare.command, disabled: bare.disabled, reason: bare.reasonText, label: bare.label },
        armed: { command: armed.command, disabled: armed.disabled, label: armed.label },
        activity: picked, tabText: tab, codesPanel,
        hostsBefore, hostsAfter: await hostCount(page), writes: netWrites.length - writesBefore,
        dictionariesCarriers: await commandCarriers(page, "admin.dictionaries"),
      };
    });

    /* ---------------- the shipped fix, asserted on the page it changes ---------------- */

    await scenario("08", "the Categories tab is read-only over values the Viewer can see, and now says why", async () => {
      /* Row 97's rebind took the Viewer's last click path into this window, which was the point of
         that repair. The paint below is still a live surface - the open-window list is kept per
         project in browser storage, so a window the administrator leaves open is inherited across a
         persona switch, which is scenario 05's booked finding and the only way a served Viewer
         stands inside the window now - so the walk re-creates that holding with the same real
         actions a person has: sign in as the administrator, walk the door, sign back in as the
         Viewer. Nothing here dispatches a command the product does not run for itself. p. 43's view
         half does not depend on this seam: every §5 read answered 200 for the Viewer in scenario 06,
         and the code dictionary is the Codes tab scenario 07 presses. */
      await loginAs(page, ADMIN);
      await openMenu(page, "organization");
      await clickMenuRow(page, "org.dictionaries");
      await poll(page, `Boolean(document.querySelector("[data-administration-page]"))`, "the administrator's window for the inheritance seam");
      await loginAs(page, VIEWER);
      const backToViewer = await session(page);
      assert(backToViewer.user_id === "preview-viewer", `the seam ended on ${JSON.stringify(backToViewer)}`);
      const inherited = await poll(page, `Boolean(document.querySelector("[data-administration-page]"))`,
        "the administration window carried across the persona switch", { beats: 12, required: false });
      assert(inherited, "the administrator's window did not survive the switch, so the read-only paint has no Viewer path left and this scenario would have to be booked as retired with the door");
      /* Surviving is not the same as painting, and the difference is the product rather than the
         clock. Measured on this head: after the switch the host is there with ADM-004n's `adminTab`
         mirror on it and no `[data-admin-body]` at all, and the panel mounts its tabs only once the
         window is activated - the first pass of this scenario timed out on exactly that. So the walk
         activates the inherited window the way a person does, and books the tabs that hands the
         Viewer, because that list is the price of the per-project holding row 96 booked. */
      const activated = await page.evaluate(`(() => {
        const tab = document.querySelector('[data-window-tab="administration"]');
        if (!tab) return "absent";
        tab.click();
        return "clicked";
      })()`);
      assert(activated === "clicked", `the shell's own strip never offered the inherited administration window to activate: ${JSON.stringify(activated)}`);
      const offered = await poll(page, STRIP_EXPR, "the tab strip of the window the Viewer activated");
      assert((offered.offered ?? []).length >= 1, `activating the inherited window painted no tabs at all: ${JSON.stringify(offered)}`);
      const opened = await openCategoriesTab(page);
      assert(opened.strip.join(",") === TAB_CODES.join(","), `the Viewer's strip reads ${opened.strip.join(",")}`);
      await pickCategoryTab(page, "baseline_type");
      const panel = await categoriesPanel(page);
      assert(!panel.error, `the Viewer's tab collapsed to its failure notice: ${JSON.stringify(panel.error)}`);
      // The read half of p. 43: everything an operator comes to the tab to look at is there.
      assert(panel.grid, "the Viewer sees no grid over two stored values");
      assert(panel.rows.map((row) => row.entry).join(",") === SEEDED.join(","), `the Viewer's grid reads ${JSON.stringify(panel.rows.map((row) => row.entry))}`);
      assert(panel.rows.every((row) => row.revision === "1"), `a row the Viewer cannot edit reads revision ${panel.rows.map((row) => row.revision).join(",")}`);
      assert(panel.count.includes("2"), `the count strip reads ${JSON.stringify(panel.count)}`);
      assert(panel.search.found, "the search box, which writes nothing, is gone too");
      // The write half: not one control that could try.
      assert(!panel.form.found, `the Viewer is offered the Add form (${JSON.stringify(panel.form)})`);
      assert(!panel.wbsForm, "the Viewer is offered the WBS rename form");
      assert(panel.rows.every((row) => !row.rename && !row.deletable && row.moves.length === 0),
        `a write control survived on the Viewer's rows: ${JSON.stringify(panel.rows)}`);
      assert(panel.rows.every((row) => row.boxes.every((disabled) => disabled === true)),
        `an attribute checkbox is still live: ${JSON.stringify(panel.rows.map((row) => row.boxes))}`);
      // The sentence this row ships.
      assert(panel.readonlyNotice, "the read-only tab states no reason for its own missing controls");
      assert(panel.readonlyNotice.includes(PRIVILEGE_SENTENCE), `the notice reads ${JSON.stringify(panel.readonlyNotice)}`);
      assert(panel.notices.some((notice) => notice.includes("Values keep their identity")), "the tab lost its own identity tip");
      const beforeClicks = netWrites.length;
      // The search box belongs to the tab's `change` listener (workspace-administration.ts:9028,
      // inside the handler registered at :8840), not to its `input` one, so a walk that only types
      // measures nothing at all - an earlier pass of this scenario read that silence as a finding.
      // Both events go, and the filter's answer is then required rather than offered.
      const typed = await page.evaluate(`(() => {
        const row = document.querySelector("[data-admin-cat-row]");
        row?.querySelector("td:last-child")?.click();
        const search = document.querySelector('[name="admin-cat-search"]');
        if (!search) return false;
        search.value = ${JSON.stringify(`${PREFIX}NONE`)};
        for (const kind of ["input", "change"]) search.dispatchEvent(new Event(kind, { bubbles: true }));
        return true;
      })()`);
      assert(typed, "the search box vanished before the interaction");
      const filtered = await poll(page, `(() => {
        const rows = [...document.querySelectorAll("[data-admin-cat-row]")];
        const notice = document.querySelector("[data-admin-category-empty]");
        if (!notice || rows.length) return null;
        return {
          rows: rows.map((row) => row.getAttribute("data-entry")),
          empty: (notice.textContent || "").trim(),
          count: (document.querySelector("[data-admin-cat-count]")?.textContent || "").trim(),
        };
      })()`, "the filter's empty answer over the Viewer's read-only grid");
      assert(filtered.empty, "the filtered tab painted neither rows nor the empty sentence");
      assert(filtered.count.startsWith("0"), `the count strip reads ${JSON.stringify(filtered.count)} over a filter that matches nothing`);
      // Clearing it must bring both values back. p. 43's first half is a live read, not a frozen page,
      // and this is the only leg of the walk that shows the Viewer's tab still asks the server.
      await page.evaluate(`(() => {
        const search = document.querySelector('[name="admin-cat-search"]');
        search.value = "";
        for (const kind of ["input", "change"]) search.dispatchEvent(new Event(kind, { bubbles: true }));
        return true;
      })()`);
      const back = await poll(page, `(() => {
        const rows = [...document.querySelectorAll("[data-admin-cat-row]")].map((row) => row.getAttribute("data-entry"));
        return rows.length === 2 ? rows : null;
      })()`, "both values repainted once the filter was cleared");
      assert(back.join(",") === SEEDED.join(","), `the values came back as ${JSON.stringify(back)} instead of ${JSON.stringify(SEEDED)}`);
      assert(netWrites.length === beforeClicks, `reading and filtering the tab as a Viewer issued ${netWrites.length - beforeClicks} write request(s): ${JSON.stringify(netWrites.slice(beforeClicks))}`);
      // Whatever the filter decided, the values themselves are untouched behind it.
      const untouched = await rest(page, "GET", `${GRID_API}/baseline_type`);
      assert((untouched.grid?.rows ?? []).map((row) => row.entry_id).join(",") === SEEDED.join(","),
        `the Viewer's browsing changed the store: ${JSON.stringify(untouched.grid?.rows?.map((row) => row.entry_id))}`);
      await capture(page, "08-viewer-read-only-tab");
      return {
        rows: panel.rows, count: panel.count, readonlyNotice: panel.readonlyNotice,
        footerNotices: panel.notices, filtered, restored: back,
        inheritedActivation: { activated, offeredTabs: offered.offered, landingTab: offered.bodyTab },
        storeWhileBrowsing: (untouched.grid?.rows ?? []).map((row) => `${row.entry_id}@${row.revision}`),
        writesWhileReadonly: netWrites.length - beforeClicks,
      };
    });

    /* ---------------- the wire ---------------- */

    await scenario("09", "the four §5 verbs refuse the Viewer before the key and the revision are consulted", async () => {
      const keyed = await restKeyed(page, DICT_API, {
        dictionary_code: "baseline_type", entry_id: `${PREFIX}V`, label: `${PREFIX} viewer keyed`, sequence: 941, is_active: true,
      }, `row96-${SHORT}-v`);
      assert(keyed.status === 403 && keyed.code === "ADMIN_PERMISSION_DENIED", `the keyed create answered ${keyed.status} ${keyed.code}`);
      const rename = await rest(page, "PUT", `${DICT_API}/baseline_type/${SEEDED[0]}`, { label: `${PREFIX} renamed`, sequence: 1, is_active: true, expected_revision: 1 });
      assert(rename.status === 403 && rename.code === "ADMIN_PERMISSION_DENIED", `the rename answered ${rename.status} ${rename.code}`);
      const stale = await rest(page, "PUT", `${DICT_API}/baseline_type/${SEEDED[0]}`, { label: `${PREFIX} stale`, sequence: 1, is_active: true, expected_revision: 9999 });
      assert(stale.status === 403 && stale.code === "ADMIN_PERMISSION_DENIED", `a stale revision answered ${stale.status} ${stale.code} instead of the privilege`);
      const move = await rest(page, "POST", `${DICT_API}/baseline_type/${SEEDED[1]}/move`, { direction: "up" });
      assert(move.status === 403 && move.code === "ADMIN_PERMISSION_DENIED", `the move answered ${move.status} ${move.code}`);
      const removed = await rest(page, "DELETE", `${DICT_API}/baseline_type/${SEEDED[0]}`, { expected_revision: 1 });
      assert(removed.status === 403 && removed.code === "ADMIN_PERMISSION_DENIED", `the delete answered ${removed.status} ${removed.code}`);
      const noRevision = await rest(page, "DELETE", `${DICT_API}/baseline_type/${SEEDED[0]}`, {});
      assert(noRevision.status === 400 && noRevision.code === "ADMIN_REQUEST_INVALID",
        `a delete that names no revision answered ${noRevision.status} ${noRevision.code}`);
      const grid = await rest(page, "GET", `${GRID_API}/baseline_type`);
      assert(grid.status === 200, `the grid read answered ${grid.status} ${grid.code}`);
      assert(grid.grid?.rows.map((row) => [row.entry_id, row.revision]).map((pair) => pair.join(":")).join(",") === `${SEEDED[0]}:1,${SEEDED[1]}:1`,
        `the refusals changed the store: ${JSON.stringify(grid.grid?.rows)}`);
      await capture(page, "09-dictionary-refusals");
      return {
        refusals: refusals.filter((entry) => entry.scenario === "09").map((entry) => ({ method: entry.method, path: entry.path, status: entry.status, code: entry.code, key: entry.key ?? null })),
        ordering: {
          keyedCreate: "403, while the administrator's keyless create answers 400 ADMIN_IDEMPOTENCY_KEY_REQUIRED (scenario 04): the key is consulted after the privilege",
          staleRevision: "403, not 409: a revision's value is consulted after the privilege",
          missingRevision: "400 ADMIN_REQUEST_INVALID: that a revision is named at all is validated before the privilege",
        },
        storeAfter: grid.grid?.rows.map((row) => ({ entry: row.entry_id, revision: row.revision, updated_by: row.updated_by })),
        rowStamp: grid.grid?.rows.map((row) => row.contract_version),
      };
    });

    await scenario("10", "the preferences write is the same privilege answer, except when the request is malformed", async () => {
      const prefs = await rest(page, "GET", PREFS_API);
      assert(prefs.status === 200 && prefs.preferences, `the preferences read answered ${prefs.status} ${prefs.code}`);
      const revision = prefs.preferences.revision ?? 1;
      const separator = await page.evaluate(`(async () => {
        const call = async (body) => {
          const response = await fetch(${JSON.stringify(PREFS_API)}, { method: "PUT", credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CUBI-Witness": "row96" }, body: JSON.stringify(body) });
          let json = null; try { json = await response.json(); } catch { json = null; }
          return { status: response.status, code: json?.code ?? null };
        };
        return {
          panelShape: await call({ code_separator: "/", expected_revision: ${revision} }),
          noRevision: await call({ code_separator: "." }),
          staleRevision: await call({ code_separator: "|", expected_revision: 9999 }),
        };
      })()`, { awaitPromise: true });
      refusals.push(
        { scenario: current, method: "PUT", path: PREFS_API, status: separator.panelShape.status, code: separator.panelShape.code },
        { scenario: current, method: "PUT", path: PREFS_API, status: separator.noRevision.status, code: separator.noRevision.code },
        { scenario: current, method: "PUT", path: PREFS_API, status: separator.staleRevision.status, code: separator.staleRevision.code },
      );
      assert(separator.panelShape.status === 403 && separator.panelShape.code === "ADMIN_PERMISSION_DENIED",
        `the panel's own preferences shape answered ${separator.panelShape.status} ${separator.panelShape.code}`);
      assert(separator.noRevision.status === 400, `a preferences body with no revision answered ${separator.noRevision.status}, which would put the privilege ahead of the request`);
      assert(separator.staleRevision.status === 403 && separator.staleRevision.code === "ADMIN_PERMISSION_DENIED",
        `a stale preferences revision answered ${separator.staleRevision.status} ${separator.staleRevision.code}`);
      const after = await rest(page, "GET", PREFS_API);
      assert(after.preferences?.code_separator === prefs.preferences.code_separator, "the refused writes moved the separator");
      await capture(page, "10-preferences-refusals");
      return {
        before: prefs.preferences, answers: separator, sentRevision: revision, readKeys: prefs.keys?.length ?? null,
        ordering: "400 for a body the route cannot read, 403 for a readable body the identity may not send",
      };
    });

    await scenario("11", "the Viewer wrote nothing: read-back, cleanup and the wire tally", async () => {
      const history = await rest(page, "GET", `${ADMIN_API}/history`);
      assert(history.status === 200, `the history read answered ${history.status} ${history.code}`);
      const mine = (history.events ?? []).filter((event) => String(event.entity_id).includes(PREFIX));
      const asViewer = mine.filter((event) => event.actor_id === "preview-viewer");
      assert(asViewer.length === 0, `the Viewer left ${asViewer.length} event(s) in the trail: ${JSON.stringify(asViewer.slice(0, 2))}`);
      // Back to the writer for the cleanup, and for the control the refusals need.
      await loginAs(page, ADMIN);
      const adminFlags = {
        users: await rest(page, "GET", USERS_API),
        profiles: await rest(page, "GET", PROFILES_API),
      };
      assert(adminFlags.users.can_edit_users === true, `the administrator's own users read says it may not write: ${JSON.stringify(adminFlags.users.can_edit_users)}`);
      assert(adminFlags.profiles.can_edit_security_profiles === true, `the administrator's profiles read says it may not write: ${JSON.stringify(adminFlags.profiles.can_edit_security_profiles)}`);
      // The panel does not survive a sign in, so walk the door again for the cleanup.
      await openMenu(page, "organization");
      await clickMenuRow(page, "org.dictionaries");
      await poll(page, `Boolean(document.querySelector("[data-administration-page]"))`, "the window for the cleanup");
      await openCategoriesTab(page);
      await pickCategoryTab(page, "baseline_type");
      for (const entryId of [...SEEDED].reverse()) await deleteValue(page, entryId);
      const panel = await categoriesPanel(page);
      assert(panel.rows.length === 0, `values survived the cleanup: ${JSON.stringify(panel.rows.map((row) => row.entry))}`);
      assert(panel.empty, "the emptied tab painted neither rows nor the empty notice");
      assert(panel.form.found, "the writer lost its Add form on the way back");
      const trail = await rest(page, "GET", `${ADMIN_API}/history`);
      const written = (trail.events ?? []).filter((event) => String(event.entity_id).includes(PREFIX));
      assert(written.length > 0, "the trail holds nothing this walk wrote");
      assert(written.every((event) => event.actor_id === "preview-admin"), `someone else is in the trail: ${JSON.stringify(written.slice(0, 2))}`);
      created.length = 0;
      // The row's headline claim, stated on the seam that can carry it. Every write this walk put on
      // the wire belongs to the administrator persona; the Viewer's own traffic is the project opens
      // the shell makes on a sign in (scenarios 01, 05, 08 twice, and 11), which are not
      // administration writes and are counted separately here so a reviewer is not told the Viewer
      // sent nothing.
      const asAdmin = netWrites.filter((entry) => entry.scenario === "04" || entry.scenario === "11");
      const administrationWrites = netWrites.filter((entry) => entry.path.startsWith(ADMIN_API));
      const viewerAdministrationWrites = administrationWrites.filter((entry) => ["05", "06", "07", "08", "09", "10"].includes(entry.scenario));
      const projectOpens = netWrites.filter((entry) => entry.path.endsWith("/open"));
      const stored = administrationWrites.filter((entry) => entry.status < 400);
      assert(viewerAdministrationWrites.length === 0, `the Viewer issued administration writes: ${JSON.stringify(viewerAdministrationWrites)}`);
      // Two seeded creates and two cleanup deletes, all of them the administrator's. Anything else
      // that reached the store, or any refusal counted as a write, stops the run here.
      assert(stored.length === 2 * SEEDED.length && stored.every((entry) => entry.scenario === "04" || entry.scenario === "11"),
        `the writes this walk stored are not the administrator's seed and cleanup: ${JSON.stringify(stored)}`);
      await capture(page, "11-cleanup");
      return {
        viewerTrailEvents: asViewer.length,
        adminFlags: { can_edit_users: adminFlags.users.can_edit_users, can_edit_security_profiles: adminFlags.profiles.can_edit_security_profiles },
        valuesRemoved: written.filter((event) => event.action && /delete/i.test(event.action)).map((event) => event.entity_id),
        trailActions: [...new Set(written.map((event) => event.action))].sort(),
        panelAfter: { rows: panel.rows.length, empty: panel.empty, form: panel.form.found },
        writesSplit: {
          administration: administrationWrites.length,
          stored: stored.length,
          administratorScenarios: asAdmin.length,
          viewerAdministration: viewerAdministrationWrites.length,
          projectOpens: projectOpens.map((entry) => `${entry.scenario}:${entry.status}`),
        },
        wireWrites: netWrites.length, wireReads: netReads.length, refusedCalls: refusals.filter((entry) => entry.status >= 400).length,
      };
    });

    assert(created.length === 0, `values left in the register: ${created.join(",")}`);
    report.waits = waits;
    report.refusals = refusals;
    report.reads = reads;
    // Every HTTP failure below is a leg this walk asked for, named by scenario, path and status,
    // with the count it expects. The Viewer's refusals are the subject of the row, so they are
    // booked here rather than filtered out of the capture: a reviewer can put each claim against
    // the request that earned it, and anything the served page refuses that is not on this list
    // stops the run instead of passing quietly.
    report.noiseAttribution = {
      apiFailures: attributeWitnessNoise(report, "apiFailures", [
        { scenario: "04", urlPath: DICT_API, status: 400, count: 1, reason: "the administrator was sent a create with no Idempotency-Key, to pin that the key check runs at all" },
        { scenario: "09", urlPath: DICT_API, status: 403, count: 1, reason: "the Viewer's keyed create, the privilege-before-key leg" },
        { scenario: "09", urlPath: `${DICT_API}/baseline_type/${SEEDED[0]}`, status: 403, count: 3, reason: "the Viewer's rename, stale-revision rename and revision-carrying delete" },
        { scenario: "09", urlPath: `${DICT_API}/baseline_type/${SEEDED[0]}`, status: 400, count: 1, reason: "the Viewer's delete that names no expected_revision, the validate-before-privilege leg" },
        { scenario: "09", urlPath: `${DICT_API}/baseline_type/${SEEDED[1]}/move`, status: 403, count: 1, reason: "the Viewer's Shift Up attempt" },
        { scenario: "10", urlPath: PREFS_API, status: 403, count: 2, reason: "the Viewer's preferences writes in the panel's shape and with a stale revision" },
        { scenario: "10", urlPath: PREFS_API, status: 400, count: 1, reason: "the Viewer's preferences body with no expected_revision, the route-before-privilege leg" },
      ]),
      exceptions: attributeWitnessNoise(report, "exceptions", []),
      consoleErrors: attributeWitnessNoise(report, "consoleErrors", []),
    };
    const unexplained = [report.apiFailures, report.exceptions, report.consoleErrors]
      .reduce((total, list) => total + (Array.isArray(list) ? list.length : 0), 0);
    assert(unexplained === 0, `unexplained noise: ${JSON.stringify({ apiFailures: report.apiFailures, exceptions: report.exceptions, consoleErrors: report.consoleErrors })}`);
    assert(dialogs.length === 0, `the Viewer's walk raised ${dialogs.length} native modal(s): ${JSON.stringify(dialogs)}`);
  } catch (error) {
    if (report) report.fatal = String(error && error.stack ? error.stack : error);
    record(current, "the walk stopped", "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  } finally {
    if (witness) await witness.stop();
    if (report) {
      report.wireWrites = netWrites.map((entry) => ({
        scenario: entry.scenario, method: entry.method, path: entry.path, status: entry.status,
        seq: entry.seq, idempotencyKey: entry.idempotencyKey, bodyBytes: entry.bodyBytes,
      }));
      report.wireReads = netReads
        .filter((entry) => entry.path.startsWith(GRID_API) || entry.path.startsWith(DICT_API) || entry.path === PREFS_API)
        .map((entry) => ({ scenario: entry.scenario, path: entry.path, status: entry.status, seq: entry.seq }));
      report.wireReadsTotal = netReads.length;
      // The eleven PNG names, so the artifact states what it holds. Row 95's ledger quotes the
      // directory for this; a reviewer should not have to open the folder to count the shots.
      report.screenshots = screenshots;
      report.harnessProbes = { reads: reads.length, refused: refusals.filter((entry) => entry.status >= 400).length };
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
