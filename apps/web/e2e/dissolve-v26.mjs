#!/usr/bin/env node
/**
 * Version 26 Edit > Dissolve acceptance (ENG-KEY-K023).
 *
 * Help v26 states the command in four places this walk has to satisfy together:
 *   - pages.txt:11284 - "To dissolve an activity, you select the activity and then choose Edit, Dissolve."
 *   - pages.txt:11287-11288 - "You cannot dissolve an activity unless it has a predecessor and successor."
 *   - pages.txt:2077 - the keyboard table's "Alt-E, O  Dissolve".
 *   - pages.txt:2920 - the command table's "Dissolve | Deletes the selected activity | Activities | Edit Toolbar".
 * pages.txt:11328-11331 adds the Retain-lag preference. The contract request
 * (docs/workspace/architecture/p6-activity-dissolve-and-fill-down-contract-request.md, section 6) asks for the
 * command to be witnessed against the served full stack rather than a unit double.
 *
 * What the eight scenarios prove, in order: the command reaches the operator from the Edit menu and the
 * toolbar; the Alt+E, O chord runs it; the row's enablement follows Help's predecessor-and-successor rule in
 * both directions; a refusal says why in Help's own terms and writes nothing; a real dissolve through the
 * toolbar rewrites the network and is reverted inside the same scenario; the durable trail records the write
 * and the refusal under the session's own tenant; a dissolve through the menu survives a reload and so does
 * its revert; and the Persian window carries the same command right-to-left.
 *
 * Every write is undone before its scenario ends, and the network is compared against the snapshot taken
 * before the first click, so a green run leaves the preview exactly as it found it.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/dissolve-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free port, its
 *   own temp database) and stops it as the first thing the finally does, because the CI witness job builds and
 *   serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a preview you already serve; then
 *   nothing is booted and nothing is stopped.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-31";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const PROJECT = "preview-rps-01";
const TENANT = "cubi-preview-tenant";
const ACTOR = "preview-planner";
const CONTRACT = "p6-activity-dissolve.v1";
// The Edit popup is scoped because the activity grid's context menu carries the same command under
// data-activity-menu-command (apps/web/src/workspace-context-menu.ts:285), and a bare attribute read would
// answer whichever of the two surfaces happens to be mounted.
const POPUP = '[data-desktop-popup="edit"]';
const MENU_ROW = `${POPUP} [data-desktop-command="edit.dissolve"]`;
const TOOLBAR = '[data-toolbar-command="toolbar.dissolve"]';
const ANY_COMMAND = '[data-desktop-command="edit.dissolve"]';
const ROW = (activityId) => `#cp-activity-grid tbody tr[data-activity-id="${activityId}"]`;
const ROWS = "#cp-activity-grid tbody tr[data-activity-id]";
const NOTICE = "[data-activity-operation-notice]";
const CTRL = 2;
const outDir = join(artifactsDir, "dissolve-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `dissolve-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const writes = [];
const dissolveResponses = [];
const dialogs = [];
const scenarios = [];
const screenshots = [];
const noiseClaims = [];

/**
 * The scenario whose body is running, or "boot" before the first one opens.
 *
 * The verdict gate counts every apiFailures / consoleErrors / exceptions entry as a reason to refuse the
 * artifact, and this walk deliberately drives refusals - a row without a successor, a GET on a POST-only
 * route - so an untagged capture cannot be told apart from an unplanned one. attributeWitnessNoise then
 * consumes an entry only against a claim made at the assertion, and publishes raw / claimed / unclaimed
 * beside the judged list.
 */
let current = "boot";

/**
 * What the next native confirm should answer.
 *
 * "dismiss" is both the initial value and what every scenario restores on the way out, so an unexpected
 * dialog - or a write leg that died before arming - cannot delete an activity. Only the two write legs set
 * "accept", and each asserts that a dialog was actually captured.
 */
let dialogDecision = "dismiss";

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
  current = id;
  dialogDecision = "dismiss";
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  } finally {
    dialogDecision = "dismiss";
  }
}

async function capture(page, name) {
  const file = `dissolve-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function key(page, keyName, code, keyCode, modifiers = 0) {
  const base = { key: keyName, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers };
  await page.cdp.send("Input.dispatchKeyEvent", { type: modifiers ? "rawKeyDown" : "keyDown", ...base });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
  await sleep(250);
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
  await page.waitFor(`document.documentElement.lang === ${JSON.stringify(locale)}`, `${locale} language`);
  await sleep(700);
}

async function loginAsPlanner(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "Planner login button is missing");
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector(ROWS, "activity rows", 30000);
  await sleep(900);
}

/**
 * One same-origin request answered with its parsed body.
 *
 * The reads and the revert go through the browser rather than a second HTTP client on purpose: the session
 * cookie this walk authenticated with is what decides scope server-side, so a request without it would
 * witness a different stack than the one the operator drives.
 */
async function api(page, method, path, body = null) {
  const payload = body === null ? null : JSON.stringify(body);
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      credentials: "same-origin",
      headers: ${JSON.stringify(payload === null ? { Accept: "application/json" } : { Accept: "application/json", "Content-Type": "application/json" })},
      ${payload === null ? "" : `body: ${JSON.stringify(payload)},`}
    });
    const text = await response.text();
    let parsed = null;
    try { parsed = JSON.parse(text); } catch { parsed = { raw: text.slice(0, 400) }; }
    return { status: response.status, body: parsed };
  })()`, { awaitPromise: true });
}

const dissolvePath = (activityId) =>
  `/api/projects/${encodeURIComponent(PROJECT)}/p6/activities/${encodeURIComponent(activityId)}/dissolve`;

/** The part of a relationship that says what it does, independent of the id the server gave it. */
const shape = (link) => [link[1], link[2], link[3], link[4], link[5]];

/**
 * The served network as one comparable value: activity ids, relationship tuples, and full records.
 *
 * A relationship is keyed by the id the server holds, so a revert that renumbered its links shows up here
 * instead of passing on a count. record_revision is dropped from the activity records because a write
 * legitimately moves it; everything else about the dissolved row has to come back identical.
 */
async function graph(page) {
  const activities = await api(page, "GET", `/api/projects/${encodeURIComponent(PROJECT)}/p6/activities`);
  const relationships = await api(page, "GET", `/api/projects/${encodeURIComponent(PROJECT)}/p6/relationships`);
  assert(activities.status === 200, `activity read answered ${activities.status}`);
  assert(relationships.status === 200, `relationship read answered ${relationships.status}`);
  const records = (activities.body?.activities ?? []).map((entry) => entry.activity);
  const links = (relationships.body?.relationships ?? []).map((entry) => entry.relationship);
  return {
    ids: records.map((row) => row.activity_id).sort(),
    records: Object.fromEntries(records.map((row) => [row.activity_id, stripRevision(row)])),
    links: links.map((row) => [row.relationship_id, row.predecessor_id, row.successor_id,
      row.relationship_type, String(row.lag_value), row.lag_unit]).sort(),
    revisions: Object.fromEntries(links.map((row) => [row.relationship_id, row.record_revision])),
    scope: activities.body?.activities?.[0]?.scope ?? null,
  };
}

function stripRevision(record) {
  const { record_revision: _revision, ...rest } = record;
  return rest;
}

function difference(left, right) {
  const differences = [];
  if (JSON.stringify(left.ids) !== JSON.stringify(right.ids)) {
    differences.push(`activities [${left.ids.join(",")}] vs [${right.ids.join(",")}]`);
  }
  const before = new Set(left.links.map(JSON.stringify));
  const after = new Set(right.links.map(JSON.stringify));
  const gained = right.links.filter((row) => !before.has(JSON.stringify(row)));
  const lost = left.links.filter((row) => !after.has(JSON.stringify(row)));
  if (gained.length || lost.length) {
    differences.push(`relationships gained ${JSON.stringify(gained)} lost ${JSON.stringify(lost)}`);
  }
  return differences;
}

/**
 * The row this walk dissolves, read off the served network instead of hard-coded.
 *
 * Help's rule needs a predecessor and a successor; a row with exactly one of each keeps the rejoin to a
 * single new link, which is what makes the receipt checkable field by field. A second guard keeps the witness
 * meaningful: the predecessor must not already reach the successor, so the rejoined link is genuinely
 * produced by the dissolve rather than already present. Which row that is, is measured from the served graph
 * so the harness follows the demo model instead of asserting against a fixture the model may outgrow.
 *
 * A third guard is the one that decides whether the revert in the same scenario can be proved at all. The
 * master API's upsert builds `actual_start`, `actual_finish` and `remaining_start` from the record already
 * stored and never from the request (src/construction_pm/http/project_lifecycle_routes.py:4378-4386), so a
 * recreated row cannot carry the actuals a completed one had - measured on the served preview, dissolving
 * A110 and recreating it leaves `status Completed -> Not Started`, `actual_start 2026-09-22 -> null`,
 * `percent_complete 100 -> null`. The witness therefore writes on a row whose record the product's own
 * create route can put back field for field, and the zero-drift assertion in `restoreGraph` stays absolute:
 * skipping a row this walk could not restore is a scope choice, and publishing a revert that silently
 * reshaped the row would be the relaxation.
 */
const UNRESTORABLE_FIELDS = ["actual_start", "actual_finish", "remaining_start"];

function pickDissolvable(snapshot) {
  const incoming = new Map();
  const outgoing = new Map();
  for (const link of snapshot.links) {
    incoming.set(link[2], [...(incoming.get(link[2]) ?? []), link]);
    outgoing.set(link[1], [...(outgoing.get(link[1]) ?? []), link]);
  }
  const candidates = [];
  let chosen = null;
  for (const id of snapshot.ids) {
    const ins = incoming.get(id) ?? [];
    const outs = outgoing.get(id) ?? [];
    if (ins.length !== 1 || outs.length !== 1) continue;
    const predecessor = ins[0][1];
    const successor = outs[0][2];
    if (predecessor === successor) continue;
    if (snapshot.links.some((link) => link[1] === predecessor && link[2] === successor)) continue;
    const record = snapshot.records[id];
    const carried = UNRESTORABLE_FIELDS.filter((field) => record?.[field] !== null && record?.[field] !== undefined);
    candidates.push({ id, carried });
    if (carried.length || chosen) continue;
    chosen = { id, predecessor, successor, incomingLink: ins[0], outgoingLink: outs[0], record };
  }
  // Every dissolvable row is published, restorable or not, so the reader can see what the walk passed over
  // and why instead of taking the harness's word that there was nothing else to write on.
  return { ...chosen, candidates };
}

/** A row Help leaves Dissolve disabled: it is missing a predecessor or a successor. */
function pickUnlinkable(snapshot) {
  const incoming = new Set(snapshot.links.map((link) => link[2]));
  const outgoing = new Set(snapshot.links.map((link) => link[1]));
  for (const id of snapshot.ids) {
    if (!incoming.has(id)) return { id, missing: "predecessor" };
    if (!outgoing.has(id)) return { id, missing: "successor" };
  }
  return null;
}

/**
 * Close whatever menu is open, by answering the menubar trigger the way an operator does.
 *
 * A walk that clicks a grid row while the Edit popup is open is not clicking a row: the popup is laid over
 * the grid, so the pointer lands on a menu row and activates that command instead. Escape is not the product's
 * dismissal for a menu - apps/web/src/workspace-desktop-shell.ts:4939 returns on it - so the trigger's own
 * toggle at :4386-4389 is the gesture that actually closes the popup, and it is the one used here.
 */
async function closeOpenMenus(page) {
  const opened = await page.evaluate(`(() => {
    const open = [...document.querySelectorAll("[data-desktop-popup]")].filter((popup) => popup.hidden === false);
    for (const popup of open) {
      document.querySelector('[data-desktop-menu="' + popup.dataset.desktopPopup + '"]')?.click();
    }
    return open.map((popup) => popup.dataset.desktopPopup);
  })()`);
  if (opened.length === 0) return opened;
  await page.waitFor(
    '[...document.querySelectorAll("[data-desktop-popup]")].every((popup) => popup.hidden !== false)',
    `menus closed after ${opened.join(", ")}`, 4000);
  return opened;
}

/**
 * What the window owns right now, as one line.
 *
 * The keyboard legs fail with the same WAIT_TIMEOUT from the outside whether a field ate the chord under the
 * typing guard (apps/web/src/workspace-desktop-shell.ts:4921), a modal took the keyboard (:4956), or the menu
 * simply never opened, so the state has to be in the failure message rather than guessed from the video.
 */
async function surfaceState(page) {
  return page.evaluate(`(() => {
    const active = document.activeElement;
    const inField = active && active.closest
      ? Boolean(active.closest("input, textarea, select, [contenteditable=true]")) : false;
    return JSON.stringify({
      openMenus: [...document.querySelectorAll("[data-desktop-popup]")]
        .filter((popup) => popup.hidden === false).map((popup) => popup.dataset.desktopPopup),
      dialogs: [...document.querySelectorAll("dialog[open]")]
        .map((node) => node.dataset.desktopDialog || node.id || node.tagName),
      activeField: inField,
      active: active ? active.tagName + "." + String(active.className || "").slice(0, 40) : "none",
      keys: (window.__dissolveKeys ?? []).slice(-6),
    });
  })()`);
}

/** Poll for the Edit popup rather than trusting one fixed sleep, and report the surface on failure. */
async function waitForEditPopup(page, ms = 6000) {
  const deadline = Date.now() + ms;
  for (;;) {
    const open = await page.evaluate(
      `Boolean(document.querySelector(${JSON.stringify(POPUP)})?.hidden === false)`);
    if (open) return true;
    if (Date.now() >= deadline) return false;
    await sleep(200);
  }
}

async function selectRow(page, activityId, modifiers = 0) {
  await closeOpenMenus(page);
  const point = await page.evaluate(`(() => {
    const row = document.querySelector(${JSON.stringify(ROW(activityId))});
    if (!row) return null;
    row.scrollIntoView({ block: "center", inline: "nearest" });
    const rect = row.getBoundingClientRect();
    const x = rect.left + Math.min(36, Math.max(12, rect.width / 4));
    const y = rect.top + rect.height / 2;
    const hit = document.elementFromPoint(x, y);
    return { x, y,
      covered: hit ? !hit.closest(${JSON.stringify(ROW(activityId))}) : true,
      hit: hit ? hit.tagName + "." + String(hit.className || "").slice(0, 40) : "nothing" };
  })()`);
  assert(point, `row ${activityId} is missing from the activity grid`);
  assert(!point.covered, `the point meant for row ${activityId} answers to ${point.hit} instead of the row`);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: point.x, y: point.y, button: "left", clickCount: 1, modifiers });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x, y: point.y, button: "left", clickCount: 1, modifiers });
  await sleep(400);
  const chosen = await page.evaluate(`(() => {
    const row = document.querySelector(${JSON.stringify(ROW(activityId))});
    return row ? row.getAttribute("aria-selected") === "true" : false;
  })()`);
  assert(chosen || modifiers, `clicking row ${activityId} did not select it: ${await surfaceState(page)}`);
}


async function selectedIds(page) {
  return page.evaluate(`(() => {
    const rows = [...document.querySelectorAll(${JSON.stringify(ROWS)})];
    return rows.filter((row) => row.getAttribute("aria-selected") === "true").map((row) => row.dataset.activityId);
  })()`);
}

async function openEditMenu(page) {
  await page.evaluate('(() => { document.querySelector(".cp-context-menu-portal")?.remove(); })()');
  await page.evaluate('(() => { const popup = document.querySelector(\'[data-desktop-popup="edit"]\'); if (popup && popup.hidden === false) return "already open"; document.querySelector(\'[data-desktop-menu="edit"]\')?.click(); return "opened"; })()');
  await page.waitFor(`Boolean(document.querySelector(${JSON.stringify(POPUP)})?.hidden === false)`, "Edit menu popup", 8000);
  await sleep(250);
}

/** How the two carriers of the command present themselves right now. */
async function commandState(page) {
  return page.evaluate(`(() => {
    const paint = (element, kind) => element ? {
      kind,
      tag: element.tagName.toLowerCase(),
      label: (element.querySelector(".cp-menubar-item-label, .cp-toolbar-label")?.textContent ?? element.textContent ?? "").trim().slice(0, 60),
      title: element.getAttribute("title") ?? "",
      aria: element.getAttribute("aria-label") ?? "",
      reason: (element.querySelector(".cp-menubar-item-reason")?.textContent ?? "").trim(),
      access: element.dataset.desktopItemAccess ?? "",
      disabled: Boolean(element.disabled) || element.getAttribute("aria-disabled") === "true",
      visible: element.getClientRects().length > 0,
    } : null;
    return {
      menu: paint(document.querySelector(${JSON.stringify(MENU_ROW)}), "menu"),
      toolbar: paint(document.querySelector(${JSON.stringify(TOOLBAR)}), "toolbar"),
      carriers: document.querySelectorAll(${JSON.stringify(ANY_COMMAND)}).length,
    };
  })()`);
}

async function noticeState(page) {
  return page.evaluate(`(() => {
    const notice = document.querySelector(${JSON.stringify(NOTICE)});
    if (!notice) return null;
    const box = notice.getBoundingClientRect();
    return {
      state: notice.dataset.state ?? "",
      role: notice.getAttribute("role") ?? "",
      text: (notice.textContent || "").trim(),
      dir: getComputedStyle(notice).direction,
      overflow: Math.round(box.right - document.documentElement.clientWidth),
    };
  })()`);
}

async function rowCount(page, activityId) {
  return page.evaluate(`document.querySelectorAll(${JSON.stringify(ROW(activityId))}).length`);
}

/**
 * Poll until the grid shows what the scenario expects, then report what it finally shows.
 *
 * The dissolve re-reads the workspace after the write commits (apps/web/src/activity-dissolve-command.ts:170
 * awaits deps.afterDissolve() before it paints the receipt), so the row leaves the table asynchronously. A
 * single immediate read would be a race rather than a verdict; bounded polling that returns the last
 * measurement still goes red when the repaint never arrives.
 */
async function rowCountSettled(page, activityId, want) {
  let count = await rowCount(page, activityId);
  for (let attempt = 0; attempt < 40 && count !== want; attempt += 1) {
    await sleep(250);
    count = await rowCount(page, activityId);
  }
  return count;
}

/**
 * Reload the workspace and require one row to be painted.
 *
 * Measured on the served preview: an HTTP write moves the read model and nothing else. A second after the
 * dissolve answered 200 the grid still painted 14 rows with A145 in it, and only a reload took the row away
 * (13 rows, A145 gone); the same happened in reverse after the revert. So a restore this walk performs over
 * the API is not finished until the window is repainted from the server - otherwise the witness would be
 * claiming a network the operator cannot see.
 */
async function reloadAndShowRow(page, activityId, label) {
  await page.navigate(`${baseUrl}/app?view=live`, ROWS, label);
  const shown = await rowCountSettled(page, activityId, 1);
  assert(shown === 1, `the grid shows ${shown} ${activityId} rows after ${label}`);
  return shown;
}

async function clickCarrier(page, via) {
  if (via === "toolbar") {
    const clicked = await page.evaluate(`(() => {
      const button = document.querySelector(${JSON.stringify(TOOLBAR)});
      if (!button || button.disabled) return false;
      button.click();
      return true;
    })()`);
    assert(clicked, "the Dissolve toolbar button is missing or disabled");
    return;
  }
  await openEditMenu(page);
  const clicked = await page.evaluate(`(() => {
    const row = document.querySelector(${JSON.stringify(MENU_ROW)});
    if (!row || row.disabled) return false;
    row.click();
    return true;
  })()`);
  assert(clicked, "the Edit > Dissolve menu row is missing or disabled");
}

/**
 * Wait for the written response and read the body the browser actually received.
 *
 * The receipt is what the server committed, so the write scenarios assert against it rather than against a
 * replay of the request: the created and removed relationship ids and the rejoined pair come from the
 * response body itself, fetched over CDP once the load finished.
 */
async function lastDissolveResponse(timeoutMs = 30000) {
  const entry = dissolveResponses[dissolveResponses.length - 1];
  assert(entry, "no dissolve response was recorded");
  const deadline = Date.now() + timeoutMs;
  while (entry.body === undefined && entry.bodyError === undefined && Date.now() < deadline) await sleep(150);
  if (entry.body === undefined) {
    throw new Error(`WITNESS_TIMEOUT: the dissolve response body never arrived (${entry.bodyError ?? "no body"} for ${entry.url})`);
  }
  return entry;
}

/**
 * One dissolve driven through a named carrier, with the product's own confirmation and receipt.
 *
 * Shared by scenarios 05 and 07 because both legs owe the same proof - selection, enablement, a confirm
 * dialog, exactly one POST, a 200 - and a command that only one carrier can perform is a carrier bug rather
 * than a passing scenario.
 */
async function writeThroughUi(page, snapshot, subject, via) {
  const beforeWrites = writes.length;
  const beforeDialogs = dialogs.length;
  const beforeResponses = dissolveResponses.length;
  await selectRow(page, subject.id);
  const selected = await selectedIds(page);
  assert(selected.length === 1 && selected[0] === subject.id, `selection is ${JSON.stringify(selected)}`);
  const state = await commandState(page);
  assert(state.menu && !state.menu.disabled, `the menu row is disabled for ${subject.id}: ${JSON.stringify(state.menu)}`);
  assert(state.toolbar && !state.toolbar.disabled, `the toolbar button is disabled for ${subject.id}: ${JSON.stringify(state.toolbar)}`);
  dialogDecision = "accept";
  try {
    await clickCarrier(page, via);
    for (let attempt = 0; attempt < 120 && dissolveResponses.length === beforeResponses; attempt += 1) await sleep(250);
  } finally {
    dialogDecision = "dismiss";
  }
  assert(dissolveResponses.length === beforeResponses + 1,
    `the ${via} click produced ${dissolveResponses.length - beforeResponses} dissolve responses`);
  assert(dialogs.length === beforeDialogs + 1, `the ${via} click produced ${dialogs.length - beforeDialogs} confirm dialogs`);
  assert(writes.length === beforeWrites + 1, `${writes.length - beforeWrites} dissolve requests were posted by the ${via} click`);
  const response = await lastDissolveResponse();
  assert(response.status === 200, `the dissolve answered ${response.status}: ${JSON.stringify(response.body).slice(0, 240)}`);
  const receipt = response.body;
  assert(receipt.contract_version === CONTRACT, `receipt contract is ${receipt.contract_version}`);
  assert(receipt.activity_id === subject.id, `receipt names ${receipt.activity_id}`);
  const joined = receipt.created_links ?? [];
  assert(joined.length === 1, `the receipt reports ${joined.length} rejoined links`);
  assert(joined[0].predecessor_id === subject.predecessor && joined[0].successor_id === subject.successor,
    `the rejoin is ${JSON.stringify(joined[0])}`);
  // Compared as sets: the engine's own order over two links is not part of the contract, the membership is.
  const removed = [...(receipt.removed_relationships ?? [])].sort();
  const owed = [subject.incomingLink[0], subject.outgoingLink[0]].sort();
  assert(JSON.stringify(removed) === JSON.stringify(owed),
    `the receipt removed ${JSON.stringify(removed)} instead of the row's own two links ${JSON.stringify(owed)}`);
  return { dialog: dialogs[dialogs.length - 1], response, receipt };
}

/**
 * Put the network back the way the snapshot found it, over the routes the Logic window uses.
 *
 * There is no Undo for this command in Help's v26 surface, so the revert is explicit: recreate the activity
 * from the record the snapshot holds, delete every link the dissolve created, recreate every link it removed
 * under its original id. The graph is then compared against the snapshot, so a revert that merely looks
 * similar cannot pass, and the window is reloaded and counted so the revert is proved where the operator
 * actually looks rather than only in the read model.
 */
async function restoreGraph(page, snapshot, subject) {
  const record = subject.record;
  const created = await api(page, "POST", `/api/projects/${encodeURIComponent(PROJECT)}/p6/activities`, {
    contract_version: "p6-activity-master-api.v1",
    activity_id: subject.id,
    name: record.name,
    short_name: record.short_name ?? null,
    wbs_id: record.wbs_id,
    activity_type: record.activity_type,
    duration_value: String(record.duration_value),
    duration_unit: record.duration_unit,
    original_duration: record.original_duration,
    status_code: record.status_code,
    percent_complete_type: record.percent_complete_type,
    leveling_priority: record.leveling_priority,
    duration_type: record.duration_type,
    // Sent from the snapshot rather than left to the route's defaults, because the upsert does read them
    // (src/construction_pm/http/project_lifecycle_routes.py:4262 and :4280 for remaining_duration and
    // percent_complete, :4408 for status, whose P6 values are the same strings the read model answers
    // with - src/construction_pm/scheduling/activity.py:17-29). Anything the route takes only from
    // an existing record is why pickDissolvable restricts the write to rows that carry none of them.
    status: record.status,
    percent_complete: record.percent_complete,
    remaining_duration: record.remaining_duration,
  });
  assert([200, 201].includes(created.status), `recreating ${subject.id} answered ${created.status}: ${JSON.stringify(created.body).slice(0, 240)}`);
  const now = await graph(page);
  const known = new Set(snapshot.links.map((row) => row[0]));
  const gained = now.links.filter((row) => !known.has(row[0]));
  const lost = snapshot.links.filter((row) => !now.links.some((row2) => row2[0] === row[0]));
  for (const row of gained) {
    const removed = await api(page, "DELETE",
      `/api/projects/${encodeURIComponent(PROJECT)}/p6/relationships/${encodeURIComponent(row[0])}`,
      { expected_revision: now.revisions[row[0]] ?? 1 });
    assert(removed.status === 200, `deleting the rejoined link ${row[0]} answered ${removed.status}: ${JSON.stringify(removed.body).slice(0, 240)}`);
  }
  for (const row of lost) {
    const link = await api(page, "POST", `/api/projects/${encodeURIComponent(PROJECT)}/p6/relationships`, {
      contract_version: "p6-relationship-api.v1",
      relationship_id: row[0],
      predecessor_id: row[1],
      successor_id: row[2],
      relationship_type: row[3],
      lag_value: row[4],
      lag_unit: row[5],
    });
    assert([200, 201].includes(link.status), `restoring ${row[0]} answered ${link.status}: ${JSON.stringify(link.body).slice(0, 240)}`);
  }
  const after = await graph(page);
  const differences = difference(snapshot, after);
  assert(differences.length === 0, `the network did not return to its starting shape: ${differences.join("; ")}`);
  // Union of both key sets, so a recreated row that answers with a field the original never carried is
  // drift too, not just a field whose value moved.
  const restored = after.records[subject.id] ?? {};
  const keys = [...new Set([...Object.keys(record), ...Object.keys(restored)])];
  const drift = keys.filter((key) => JSON.stringify(record[key]) !== JSON.stringify(restored[key]));
  assert(drift.length === 0, `the recreated row differs on ${drift.join(", ")}: ${JSON.stringify(drift.map((key) => [record[key], restored[key]]))}`);
  // And the painted grid, not only the read model: the revert was performed over the API, so the window has
  // to be repainted from the server before the walk is allowed to call the row restored.
  await reloadAndShowRow(page, subject.id, "the revert and a reload");
  return { activities: after.ids.length, relationships: after.links.length, linksRemoved: gained.length,
    linksRestored: lost.length, gridPaintedAfterReload: true };
}

/**
 * What the served network must look like while one row is dissolved.
 *
 * The expected rejoin is the receipt's own created link, not a re-derivation: two independent surfaces - the
 * command's response and the read model the Logic window paints - have to agree, and a third hand-written
 * expectation would only prove that the harness agrees with itself. Comparison is on shape rather than id,
 * because the server names the rejoined link itself; that new id is then required to be exactly one.
 */
function writtenDifference(snapshot, subject, live, joined) {
  const differences = [];
  const expectedShape = [joined.predecessor_id, joined.successor_id, joined.relationship_type,
    String(joined.lag_value), joined.lag_unit];
  const removed = new Set([subject.incomingLink[0], subject.outgoingLink[0]]);
  const expected = snapshot.links.filter((row) => !removed.has(row[0])).map(shape).sort();
  const actual = live.links.map(shape).sort();
  const before = new Set(expected.map(JSON.stringify));
  const after = new Set(actual.map(JSON.stringify));
  const gained = actual.filter((row) => !before.has(JSON.stringify(row)));
  const lost = expected.filter((row) => !after.has(JSON.stringify(row)));
  if (JSON.stringify(live.ids.filter((id) => id !== subject.id)) !== JSON.stringify(snapshot.ids.filter((id) => id !== subject.id))) {
    differences.push(`activity ids are ${JSON.stringify(live.ids)}`);
  }
  if (gained.length !== 1) differences.push(`${gained.length} new link shapes: ${JSON.stringify(gained)}`);
  if (lost.length) differences.push(`links missing besides the dissolved row's own: ${JSON.stringify(lost)}`);
  if (gained.length === 1 && JSON.stringify(gained[0]) !== JSON.stringify(expectedShape)) {
    differences.push(`the read model joins ${JSON.stringify(gained[0])} while the receipt promised ${JSON.stringify(expectedShape)}`);
  }
  return differences;
}

function writeReport(extra) {
  const report = {
    kind: "dissolve-v26",
    help: "G57535-02 v26 pages.txt:11284-11288, 2077, 2920, 11328-11331",
    command: "edit.dissolve",
    contract: CONTRACT,
    registerKey: "K023",
    baseUrl,
    project: PROJECT,
    // Clause 4: the gate attributes an artifact only to a code state it names itself, and it refuses when
    // gitHead and testedCodeSha disagree.
    gitHead: gitHead(),
    testedCodeSha,
    generatedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    writes,
    dissolveResponses: dissolveResponses.map((entry) => ({ scenario: entry.scenario, status: entry.status, body: entry.body })),
    dialogs,
    ...extra,
  };
  // Claim only the refusals this walk asserts: scenario 04 posts a dissolve for a row Help says cannot be
  // dissolved and reads the POST-only route with GET. Anything else that lands in apiFailures stays
  // unclaimed and turns the artifact red, which is the point of attributing rather than clearing.
  report.noiseAttribution = {
    apiFailures: attributeWitnessNoise(report, "apiFailures", noiseClaims),
    consoleErrors: attributeWitnessNoise(report, "consoleErrors", []),
    exceptions: attributeWitnessNoise(report, "exceptions", []),
  };
  // The verdict is stamped here rather than in main's teardown because `report` is a local of this function:
  // a stamp outside it is a ReferenceError, and the artifact never reaches the gate.
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  writeFileSync(join(evidenceDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  const failed = scenarios.filter((entry) => entry.status !== "pass").length;
  log(`\nreport: ${scenarios.length - failed}/${scenarios.length} scenarios passed -> ${join(outDir, "report.json")}`);
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness witnesses
  // nothing at all. When the variable is set, this stays the attach path it always was.
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Page.enable");
  // Every keydown the window sees, kept across the reload in scenario 07. The chord legs go red with the same
  // timeout whether the shell never received the key, a focused field ate it under the typing guard
  // (apps/web/src/workspace-desktop-shell.ts:4921), or a modal owned the keyboard (:4956), and the bubble
  // phase is where defaultPrevented has already been settled by the shell's own handler.
  await page.cdp.send("Page.addScriptToEvaluateOnNewDocument", {
    source: `window.__dissolveKeys = [];
      window.addEventListener("keydown", (event) => {
        const target = event.target;
        window.__dissolveKeys.push({
          key: event.key,
          code: event.code,
          alt: event.altKey,
          shift: event.shiftKey,
          ctrl: event.ctrlKey,
          prevented: event.defaultPrevented,
          target: target ? target.tagName + "." + String(target.className || "").slice(0, 30) : "none",
        });
        if (window.__dissolveKeys.length > 60) window.__dissolveKeys.shift();
      });`,
  });
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push({ scenario: current,
      text: params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception" });
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push({ scenario: current,
      text: (params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" ") });
  });
  const pendingBodies = new Map();
  page.cdp.on("Network.responseReceived", (params) => {
    const response = params.response ?? {};
    const url = String(response.url ?? "");
    if (url.split("?")[0].endsWith("/dissolve")) {
      const entry = { scenario: current, url, status: response.status, body: undefined };
      dissolveResponses.push(entry);
      pendingBodies.set(params.requestId, entry);
    }
    if (response.status < 400) return;
    apiFailures.push({ scenario: current, url, status: response.status });
  });
  page.cdp.on("Network.loadingFinished", (params) => {
    const entry = pendingBodies.get(params.requestId);
    if (!entry) return;
    pendingBodies.delete(params.requestId);
    page.cdp.send("Network.getResponseBody", { requestId: params.requestId }).then((result) => {
      const text = String(result?.body ?? "");
      try {
        entry.body = JSON.parse(text);
      } catch {
        entry.body = { raw: text.slice(0, 600) };
      }
    }).catch((error) => {
      entry.bodyError = String(error && error.message ? error.message : error);
    });
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const request = params.request ?? {};
    if (request.method !== "POST") return;
    if (!String(request.url ?? "").split("?")[0].endsWith("/dissolve")) return;
    writes.push({ scenario: current, url: request.url, post: request.postData ?? "" });
  });
  // The confirmation is the browser's own dialog - apps/web/src/activity-dissolve-command.ts:372 calls
  // window.confirm, the same surface main.ts uses for Delete Activity - so it is answered over CDP and its
  // message is kept. That sentence is the product's restatement of Help's rejoin rule; a walk that never
  // recorded it could not say the operator was told what the command would do.
  page.cdp.on("Page.javascriptDialogOpening", (params) => {
    const accept = dialogDecision === "accept";
    dialogs.push({ scenario: current, accept, type: params.type ?? "", message: params.message ?? "" });
    page.cdp.send("Page.handleJavaScriptDialog", { accept, promptText: "" }).catch(() => {});
  });

  let subject = null;
  let snapshot = null;
  let unlinkable = null;
  const measurements = {};

  try {
    await loginAsPlanner(page);
    // The workspace chooses its language from the browser (apps/web/src/main.ts:9547 reads navigator.language),
    // so an unpinned boot is locale-dependent. Pinning English here is what makes the register's claim -
    // Help's English sentence against CUBI's English caption - testable at all; scenario 08 is the one place
    // that switches to Persian deliberately and back.
    await setLanguage(page, "en");

    snapshot = await graph(page);
    subject = pickDissolvable(snapshot);
    unlinkable = pickUnlinkable(snapshot);
    assert(subject.id, `no activity on the served network has exactly one predecessor and one successor and a record this walk can recreate: ${JSON.stringify(subject.candidates)}`);
    assert(unlinkable, "the served network holds no activity missing a predecessor or a successor");
    assert(snapshot.ids.length >= 3, `the served project holds ${snapshot.ids.length} activities`);
    measurements.subject = { id: subject.id, predecessor: subject.predecessor, successor: subject.successor,
      incomingLink: subject.incomingLink[0], outgoingLink: subject.outgoingLink[0],
      dissolvable: subject.candidates };
    assert(subject.candidates.some((row) => row.carried.length),
      `the restorable-row rule is untested here: no dissolvable row of ${subject.candidates.length} carries an unrestorable field`);
    measurements.unlinkable = unlinkable;
    measurements.initial = { activities: snapshot.ids.length, relationships: snapshot.links.length };
    // The scope these reads answer under is the signed-in session's, which is what line 6 asked about: an
    // invented "default"/"default" scope would surface here rather than in a unit double.
    measurements.scope = snapshot.scope;
    assert(snapshot.scope?.tenant_id === TENANT && snapshot.scope?.project_id === PROJECT,
      `the activity read is scoped to ${JSON.stringify(snapshot.scope)}, not the signed-in session`);

    await scenario("01", "Edit > Dissolve reaches the menu and the toolbar", async () => {
      await selectRow(page, subject.id);
      const reach = await commandState(page);
      assert(reach.carriers >= 2, `only ${reach.carriers} Dissolve controls rendered`);
      assert(reach.menu && !reach.menu.disabled, `menu row is ${JSON.stringify(reach.menu)}`);
      assert(reach.menu.access === "o", `menu access letter is ${reach.menu.access}, Help's Edit > Dissolve is O (pages.txt:2077)`);
      assert(/dissolve/i.test(reach.menu.label), `menu label is ${reach.menu.label}`);
      assert(reach.toolbar && !reach.toolbar.disabled, `toolbar button is ${JSON.stringify(reach.toolbar)}`);
      assert(/dissolve/i.test(`${reach.toolbar.label} ${reach.toolbar.title}`), `toolbar caption is ${reach.toolbar.label}`);
      await openEditMenu(page);
      const painted = await commandState(page);
      assert(painted.menu.visible, `the menu row is not painted while the Edit menu is open: ${JSON.stringify(painted.menu)}`);
      await capture(page, "01-edit-dissolve-reach");
      return { carriers: reach.carriers, menu: reach.menu.label, access: reach.menu.access,
        toolbar: reach.toolbar.label, toolbarTitle: reach.toolbar.title };
    });

    await scenario("02", "Alt+E then O runs the command, and cancelling writes nothing", async () => {
      await selectRow(page, subject.id);
      const beforeWrites = writes.length;
      const beforeDialogs = dialogs.length;
      await key(page, "e", "KeyE", 69, 1);
      const opened = await waitForEditPopup(page);
      assert(opened, `Alt+E never opened the Edit menu: ${await surfaceState(page)}`);
      await key(page, "o", "KeyO", 79);
      for (let attempt = 0; attempt < 40 && dialogs.length === beforeDialogs; attempt += 1) await sleep(250);
      assert(dialogs.length === beforeDialogs + 1, `the Alt+E, O chord raised ${dialogs.length - beforeDialogs} confirm dialogs`);
      const dialog = dialogs[dialogs.length - 1];
      assert(dialog.accept === false, "the cancel leg accepted its own confirmation");
      assert(dialog.message.includes(subject.id), `the confirmation does not name the row: ${dialog.message}`);
      assert(/dissolve|rejoin|predecessor|successor/i.test(dialog.message), `confirmation is ${dialog.message}`);
      await sleep(800);
      assert(writes.length === beforeWrites, "the chord posted a dissolve after the operator cancelled");
      const after = await graph(page);
      const differences = difference(snapshot, after);
      assert(differences.length === 0, `cancelling changed the network: ${differences.join("; ")}`);
      await capture(page, "02-alt-e-o-confirm");
      return { chord: "Alt+E, O", confirmation: dialog.message, activities: after.ids.length };
    });

    await scenario("03", "Help's predecessor-and-successor rule drives enablement", async () => {
      await selectRow(page, unlinkable.id);
      const blocked = await commandState(page);
      assert(blocked.menu?.disabled, `the menu row stayed enabled for ${unlinkable.id}: ${JSON.stringify(blocked.menu)}`);
      assert(blocked.toolbar?.disabled, `the toolbar button stayed enabled for ${unlinkable.id}: ${JSON.stringify(blocked.toolbar)}`);
      const reason = `${blocked.menu?.reason ?? ""} ${blocked.toolbar?.title ?? ""}`.trim();
      assert(/predecessor and a successor|both a predecessor/i.test(reason), `the disabled reason is ${reason}`);
      await selectRow(page, subject.id);
      const allowed = await commandState(page);
      assert(allowed.menu && !allowed.menu.disabled, `the menu row is disabled for ${subject.id}: ${JSON.stringify(allowed.menu)}`);
      assert(allowed.toolbar && !allowed.toolbar.disabled, `the toolbar button is disabled for ${subject.id}: ${JSON.stringify(allowed.toolbar)}`);
      assert(!allowed.menu.reason, `the enabled menu row still carries a reason: ${allowed.menu.reason}`);
      await openEditMenu(page);
      await capture(page, "03-precondition-enabled-disabled");
      return { disabledRow: unlinkable.id, missing: unlinkable.missing, reason: reason.slice(0, 200), enabledRow: subject.id };
    });

    await scenario("04", "a refusal carries Help's reason and writes nothing", async () => {
      // First the window's own refusal: two selected rows are not the one activity Help dissolves.
      const other = snapshot.ids.find((id) => id !== subject.id && id !== unlinkable.id);
      assert(other, "the served project has no third activity to select alongside the target");
      await selectRow(page, other);
      await selectRow(page, subject.id, CTRL);
      const selected = await selectedIds(page);
      assert(selected.length === 2, `multi-selection is ${JSON.stringify(selected)}`);
      const beforeWrites = writes.length;
      const state = await commandState(page);
      assert(state.menu && !state.menu.disabled, `the menu row is disabled with ${subject.id} primary: ${JSON.stringify(state.menu)}`);
      await clickCarrier(page, "menu");
      for (let attempt = 0; attempt < 40; attempt += 1) {
        const painted = await noticeState(page);
        if (painted?.state === "error") break;
        await sleep(250);
      }
      const notice = await noticeState(page);
      assert(notice && notice.state === "error", `no refusal was painted: ${JSON.stringify(notice)}`);
      assert(/one activity at a time/i.test(notice.text) && notice.text.includes("2"), `refusal is ${notice.text}`);
      assert(notice.role === "alert", `the refusal is announced as ${notice.role}`);
      assert(writes.length === beforeWrites, "the window's refusal posted a dissolve");
      assert(dialogs.length === 0 || dialogs[dialogs.length - 1].scenario !== "04", "the refusal asked to confirm a write it never made");
      const untouched = await graph(page);
      assert(difference(snapshot, untouched).length === 0, "the window's refusal changed the network");

      // Then the engine's refusal, on the row Help says cannot be dissolved, and the verb the route refuses.
      const refused = await api(page, "POST", dissolvePath(unlinkable.id),
        { idempotency_key: `dissolve-v26-refusal-${unlinkable.id}`, expected_revision: 1, retain_lag: false });
      noiseClaims.push({ scenario: "04", reason: `Help's precondition refused ${unlinkable.id}`,
        urlPath: dissolvePath(unlinkable.id), status: 409 });
      assert(refused.status === 409, `the unlinked row answered ${refused.status}: ${JSON.stringify(refused.body).slice(0, 240)}`);
      assert(refused.body?.code === "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS", `refusal code is ${refused.body?.code}`);
      assert(refused.body?.message_key === "error.dissolve.requires_links", `message key is ${refused.body?.message_key}`);
      assert(refused.body?.contract_version === CONTRACT, `envelope contract is ${refused.body?.contract_version}`);
      assert(writes.length === beforeWrites + 1, `${writes.length - beforeWrites} dissolve POSTs where this leg posted exactly one`);
      const wrongVerb = await api(page, "GET", dissolvePath(subject.id));
      noiseClaims.push({ scenario: "04", reason: "GET on the POST-only dissolve route",
        urlPath: dissolvePath(subject.id), status: 405 });
      assert(wrongVerb.status === 405, `GET on the dissolve route answered ${wrongVerb.status}`);
      assert(wrongVerb.body?.contract_version === CONTRACT,
        `the verb refusal is not the dissolve family's envelope: ${JSON.stringify(wrongVerb.body).slice(0, 240)}`);
      const after = await graph(page);
      const differences = difference(snapshot, after);
      assert(differences.length === 0, `the refusals changed the network: ${differences.join("; ")}`);
      await selectRow(page, subject.id);
      await capture(page, "04-refusal-with-help-reason");
      return { notice: notice.text, refusedActivity: unlinkable.id, refused: refused.body, verb: wrongVerb.body };
    });

    await scenario("05", "the toolbar dissolve writes the rejoin, and the scenario reverts it", async () => {
      const { dialog, receipt } = await writeThroughUi(page, snapshot, subject, "toolbar");
      assert(dialog.accept, "the write leg dismissed its own confirmation");
      const joined = receipt.created_links[0];
      assert(joined.relationship_type === "FS", `the rejoined type is ${joined.relationship_type}, not Help's composite rule`);
      assert(String(joined.lag_value) === "0" && receipt.retain_lag === false,
        `lag survived a dissolve without the Retain-lag preference: ${JSON.stringify(joined)}`);
      const gone = await rowCountSettled(page, subject.id, 0);
      assert(gone === 0, `the grid still shows ${gone} ${subject.id} rows after the dissolve`);
      const painted = await noticeState(page);
      assert(painted?.state === "ok", `the receipt notice is ${JSON.stringify(painted)}`);
      assert(painted.text.includes(subject.id) && painted.text.includes(subject.successor), `receipt notice is ${painted.text}`);
      const written = await graph(page);
      const differences = writtenDifference(snapshot, subject, written, joined);
      assert(differences.length === 0, `the written network is not the rejoin Help describes: ${differences.join("; ")}`);
      assert(written.records[subject.id] === undefined, `${subject.id} survived its own dissolve in the read model`);
      await capture(page, "05-dissolved-network");
      const restored = await restoreGraph(page, snapshot, subject);
      return { confirmation: dialog.message, notice: painted.text, createdRelationships: receipt.created_relationships,
        removedRelationships: receipt.removed_relationships, projectRevision: receipt.project_revision, restored };
    });

    await scenario("06", "the durable trail records the write and the refusal", async () => {
      const audit = await api(page, "GET", `/api/projects/${encodeURIComponent(PROJECT)}/audit?limit=200`);
      assert(audit.status === 200, `the audit read answered ${audit.status}`);
      const events = audit.body?.events ?? [];
      const success = events.filter((event) => event.action === "activity.dissolve" && event.entity_id === subject.id);
      const refusals = events.filter((event) => event.action === "activity.dissolve.refused");
      assert(success.length >= 1, `no activity.dissolve event for ${subject.id} among ${events.length} events`);
      const write = success[success.length - 1];
      assert(write.entity_kind === "activity_dissolve", `entity kind is ${write.entity_kind}`);
      assert(write.actor_user_id === ACTOR, `actor is ${write.actor_user_id}`);
      assert(write.tenant_id === TENANT, `the write was audited under ${write.tenant_id}, not the session's tenant`);
      assert(write.project_id === PROJECT, `the write was audited under ${write.project_id}`);
      assert(write.detail?.created_relationships >= 1 && write.detail?.removed_relationships >= 1,
        `detail is ${JSON.stringify(write.detail)}`);
      assert(Number.isSafeInteger(write.detail?.project_revision), `project revision is ${write.detail?.project_revision}`);
      assert(refusals.length >= 1, `the ${unlinkable.id} refusal left no audit row`);
      const refusal = refusals.find((event) => event.entity_id === "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS") ?? refusals[0];
      assert(refusal.tenant_id === TENANT && refusal.actor_user_id === ACTOR, `refusal row is ${JSON.stringify(refusal)}`);
      assert(refusal.audit_id < write.audit_id,
        `the trail orders the refusal after the write: ${refusal.audit_id} then ${write.audit_id}`);
      return { events: events.length, write, refusal };
    });

    await scenario("07", "a menu dissolve survives a reload, and so does its revert", async () => {
      const { receipt } = await writeThroughUi(page, snapshot, subject, "menu");
      const gone = await rowCountSettled(page, subject.id, 0);
      assert(gone === 0, `the grid still shows ${gone} ${subject.id} rows before the reload`);
      await page.navigate(`${baseUrl}/app?view=live`, ROWS, "reload after the dissolve");
      await sleep(1400);
      assert((await rowCount(page, subject.id)) === 0, `${subject.id} came back on its own after a reload`);
      const reloaded = await graph(page);
      const differences = writtenDifference(snapshot, subject, reloaded, receipt.created_links[0]);
      assert(differences.length === 0, `the reload does not serve the written network: ${differences.join("; ")}`);
      await capture(page, "07-persisted-dissolve");
      const restored = await restoreGraph(page, snapshot, subject);
      // `restoreGraph` already reloaded once to prove the revert reaches the window; this second reload is a
      // different claim - that the restored row is the server's answer and not a repaint that has not yet
      // settled, so the walk reads the grid a window-load later and requires the same single row.
      await page.navigate(`${baseUrl}/app?view=live`, ROWS, "reload after the revert");
      await sleep(1400);
      const back = await rowCount(page, subject.id);
      assert(back === 1, `the grid shows ${back} ${subject.id} rows after the revert and its reload`);
      const settled = await graph(page);
      const finalDifferences = difference(snapshot, settled);
      assert(finalDifferences.length === 0, `the reloaded network is not the one the walk started with: ${finalDifferences.join("; ")}`);
      measurements.afterReload = { activities: settled.ids.length, relationships: settled.links.length };
      return { createdRelationships: receipt.created_relationships, reloadedActivities: settled.ids.length,
        reloadedRelationships: settled.links.length, restored };
    });

    await scenario("08", "the Persian window carries Dissolve right-to-left", async () => {
      await setLanguage(page, "fa");
      await selectRow(page, unlinkable.id);
      const blocked = await commandState(page);
      assert(blocked.menu?.disabled, `the Persian menu row is enabled for ${unlinkable.id}: ${JSON.stringify(blocked.menu)}`);
      assert(/انحلال/.test(blocked.menu.reason), `Persian disabled reason is ${blocked.menu.reason}`);
      assert(/انحلال/.test(blocked.toolbar.title), `Persian toolbar caption is ${blocked.toolbar.title}`);
      await selectRow(page, subject.id);
      const allowed = await commandState(page);
      assert(allowed.menu && !allowed.menu.disabled, `the Persian menu row is disabled for ${subject.id}: ${JSON.stringify(allowed.menu)}`);
      assert(allowed.menu.label === "انحلال", `Persian menu label is ${allowed.menu.label}`);
      assert(allowed.toolbar.label === "انحلال", `Persian toolbar label is ${allowed.toolbar.label}`);
      const beforeWrites = writes.length;
      const beforeDialogs = dialogs.length;
      await clickCarrier(page, "toolbar");
      for (let attempt = 0; attempt < 40 && dialogs.length === beforeDialogs; attempt += 1) await sleep(250);
      assert(dialogs.length === beforeDialogs + 1, `the Persian command raised ${dialogs.length - beforeDialogs} confirm dialogs`);
      const dialog = dialogs[dialogs.length - 1];
      assert(dialog.accept === false, "the Persian leg accepted its own confirmation");
      assert(/انحلال/.test(dialog.message), `Persian confirmation is ${dialog.message}`);
      assert(dialog.message.includes(subject.id), `the Persian confirmation does not name ${subject.id}`);
      assert(writes.length === beforeWrites, "the Persian leg posted a dissolve behind its dismissed confirmation");
      const direction = await page.evaluate('getComputedStyle(document.querySelector(".cp-workspace") ?? document.body).direction');
      assert(direction === "rtl", `the workspace direction is ${direction}`);
      await openEditMenu(page);
      const painted = await commandState(page);
      assert(painted.menu.visible, "the Persian menu row is not painted while the Edit menu is open");
      const overflow = await page.evaluate(`(() => {
        const row = document.querySelector(${JSON.stringify(MENU_ROW)});
        if (!row) return null;
        const box = row.getBoundingClientRect();
        return Math.max(0, Math.round(box.right - document.documentElement.clientWidth));
      })()`);
      assert(overflow === 0, `the Persian menu row overflows the viewport by ${overflow}px`);
      await capture(page, "08-fa-rtl-dissolve");
      await setLanguage(page, "en");
      const ended = await graph(page);
      const differences = difference(snapshot, ended);
      assert(differences.length === 0, `the Persian leg changed the network: ${differences.join("; ")}`);
      measurements.final = { activities: ended.ids.length, relationships: ended.links.length };
      return { direction, label: allowed.menu.label, reason: blocked.menu.reason.slice(0, 200),
        confirmation: dialog.message, overflow, relationships: ended.links.length };
    });

    log(`\nAll ${scenarios.length} dissolve scenarios passed`);
  } catch (error) {
    exceptions.push({ scenario: current, text: String(error && error.stack ? error.stack : error) });
    // The crash has to reach the list the verdict is computed from, or an aborted run writes a passing
    // artifact: this catch sits in main while the stamp lives in writeReport.
    scenarios.push({ id: "dissolve-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
    process.exitCode = 1;
  } finally {
    // What the window was last handed, and what it was holding, goes into the artifact: a red keyboard leg
    // is only reviewable if the report can say whether the shell saw the chord at all.
    try {
      measurements.keyTrace = await page.evaluate("window.__dissolveKeys ?? []");
      measurements.surface = JSON.parse(await surfaceState(page));
    } catch {
      measurements.surface = "the page was already gone";
    }
    if (witness) await witness.stop();
    // Whatever happened above, the report says what the preview was left holding, so a reviewer can see
    // whether a red run also left a dissolved activity behind.
    writeReport(measurements);
    await chrome.stop();
  }
}

await main();
