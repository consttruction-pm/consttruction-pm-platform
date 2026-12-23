#!/usr/bin/env node
/**
 * Row 95 — the Admin Categories dialog, walked in Chromium.
 *
 * Rows 93 and 94 walked the Users half of the Administration window. This row
 * moves to §5 of G57530-01 (printed pp. 43-51), the dialog the guide opens with
 * "Choose Admin, Admin Categories" and then works tab by tab: ten categories, a
 * grid of values, Shift Up/Down for order, Shift Right/Left for the one tab the
 * guide describes as hierarchical, and two deletes (p. 49's risk children,
 * p. 51's in-use unit) that are supposed to stop and ask. Nothing had walked this
 * dialog in a browser: the routes were tested
 * (`tests/test_admin_categories_v26.py`) and the client code existed, but no
 * witness had pressed the panel's own buttons.
 *
 * Help authority (G57530-01, chapter 5):
 *   - p. 43 "Choose Admin, Admin Categories" and the Add/Edit/Delete Categories
 *     privilege (catalogue p. 61 `global.add_edit_delete_categories`,
 *     administration_api.py:96). The WBS rename additionally needs the
 *     Preferences box (p. 66 `global.edit_admin_preferences`) because it is a
 *     preferences write (workspace-administration.ts:1717-1729);
 *   - p. 44 Baseline Types: Add, type the value, Delete then "Click Yes", and the
 *     Tip "To change the order in which … categories are listed, select the …
 *     click Shift Up or Shift Down";
 *   - p. 45 the WBS Category tab "displays the current name of the WBS category,
 *     for example Project Phase", and "(This name will appear in the associated
 *     tab on the left side of this dialog box)", with the Note that "values and
 *     value assignments do not change";
 *   - pp. 46-48 Document Categories and Document Status: the same double-click
 *     rename, the same Shift Up/Down Tip, Delete then Yes;
 *   - p. 49 Risk Categories: "Shift up, Shift down, Shift Right, or Shift Left, as
 *     applicable", and the Note "Deleting a risk category deletes all children and
 *     their assignments";
 *   - p. 50 Notebook Topics: "Mark the checkbox in the appropriate column to make
 *     the new notebook available in EPS, Project, WBS, or Activity views";
 *   - pp. 50-51 Units of Measure: Unit Abbreviation is the label, Unit Name the
 *     name, and "If the units of measure you attempt to delete is in use, a
 *     message will prompt you … Click Yes to continue deleting. The unit of
 *     measure is deleted from the resource, but the resource remains."
 *
 * What this walk books rather than smooths over, all of it read off the served
 * page and the wire: the Admin, Categories command opens the window on the
 * *Dictionaries* tab, so the operator clicks once more to reach the surface the
 * menu names (main.ts:3906); Help's "Click Yes" is never a modal — no
 * `Page.javascriptDialogOpening` event arrives anywhere in this walk, and the
 * confirmation is a paragraph inside the tab (`data-admin-cat-confirm`,
 * workspace-administration.ts:6319-6330) raised from the grid the panel already
 * holds (7332-7346), so only the two cases the catalogue flags stop at all and
 * every other Delete is a single click with no Yes in front of it; Help renames by
 * double-clicking the row while the served dialog offers a Rename button; the
 * rename re-sends the whole entry — `parent_entry_id` and the view columns
 * included (:1466-1475) — because the server rebuilds the row from the payload;
 * and the notebook columns write through that same entry, so a view checkbox and a
 * label share one revision.
 *
 * Two seams on this surface turned out to be broken rather than merely unwalked, and
 * the walk fails if either closes again. The grid reply stamped its contract on the
 * envelope only while the client refuses an unstamped row, so any category holding a
 * value blanked the tab; and the grid reply carried the catalogue's tab object with no
 * `has_references`, which is the flag the "In use" header and cell switch on
 * (workspace-administration.ts:6252, 6261, 6289) and which only the tabs route injected
 * (administration_application.py:945) - so a tracked tab counted assignments into a
 * column the page never painted. Both are fixed in `src/`, and scenario 02 and scenario
 * 05 read them off the served page rather than off the source.
 *
 * Nothing here reaches for a platform-owner session. Every write is the served
 * "Project administrator" persona, whose coarse role carries both boxes (§8
 * pp. 61, 66), and each scenario deletes what it created, leaving the ten tabs on
 * this project as the opening read found them. The one record this walk keeps
 * beyond the categories is a material resource minted to make p. 51's "in use"
 * true; its unit is detached exactly as the guide says, and the resource is
 * deleted at the end of that scenario.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/admin-categories-v26.mjs
 *
 * Boots its own full-stack preview through e2e/witness-boot.mjs and stops it first
 * in the finally. Set CUBI_PREVIEW_URL to attach to a preview you already serve.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "admin-categories-v26");
mkdirSync(outDir, { recursive: true });

const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07", "08", "09"];
const STAMP = Date.now().toString(36).toUpperCase();
const SHORT = STAMP.slice(-5).toLowerCase();
const ADMIN = "Project administrator";
const SEALED = "preview-rps-01";
const ADMIN_API = `/api/projects/${SEALED}/administration`;
const GRID_API = `${ADMIN_API}/categories`;
const DICT_API = `${ADMIN_API}/dictionaries`;
const RESOURCES_API = `/api/projects/${SEALED}/p6/resources`;
const TAB_CODES = [
  "baseline_type", "expense_category", "wbs_category", "document_type", "document_status",
  "risk_category", "notebook_topic", "unit_of_measure", "cost_category", "issue_type",
];
const WBS_DEFAULT = "Project Phase";
const PREFIX = `W${SHORT}`;

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const reads = [];
const writes = [];
/* The dialog's own writes, off the wire. `writes` only sees the requests this
 * harness makes, and row 95 is about which verb the *panel* chose for a create, a
 * checkbox, a rename and a confirmed delete. Every non-GET call under /api/
 * arrives here with its method, body and, for a create, the Idempotency-Key
 * header the client minted. Harness probes are tagged out by the X-CUBI-Witness
 * header below. */
const netWrites = [];
const netReads = [];
const inFlight = new Map();
// pp. 44, 46-51 say "Click Yes" seven times. Any modal the dialog raises lands
// here, which is how the walk can state that this surface has no modal at all.
const dialogs = [];
// Every time the walk had to walk the window back onto the Categories tab because a shell render
// moved it off, one record lands here: how many beats the recovery took and in which scenario.
const holds = [];
// Which write each panel read followed, whether the application's own reload was seen on the wire, and
// how long the walk waited for it. The register quotes these numbers instead of a sleep constant.
const settles = [];
// One counter shared by the read and the write capture, stamped onto every answer the CDP listener
// records, so the walk can tell a reload that followed its own write from one that followed the last.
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
  const file = `admin-categories-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/* ------------------------------------------------------------------ *
 * The seams this row needs
 * ------------------------------------------------------------------ */

/** One fetch from inside the served page, so it carries the browser's own cookie. */
async function rest(page, method, path, body = null) {
  const answer = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: ${body ? '{ "Content-Type": "application/json", "X-CUBI-Witness": "row95" }' : '{ "X-CUBI-Witness": "row95" }'},
      body: ${body === null ? "undefined" : JSON.stringify(JSON.stringify(body))},
      credentials: "same-origin",
      redirect: "manual",
    });
    let json = null;
    try { json = await response.json(); } catch { json = null; }
    const entry = (row) => row && ({
      entry_id: row.entry_id, label: row.label, sequence: row.sequence,
      revision: row.revision, parent_entry_id: row.parent_entry_id ?? null,
      attributes: row.attributes ?? null, is_active: row.is_active ?? null,
      updated_by: row.updated_by ?? null,
    });
    return {
      status: response.status,
      code: json?.code ?? null,
      contract_version: json?.contract_version ?? null,
      tabs: Array.isArray(json?.tabs) ? json.tabs.map((tab) => ({
        code: tab.code, en: tab.en, fa: tab.fa ?? null,
        ordering: tab.ordering ?? null, create: tab.create ?? null, rename: tab.rename ?? null,
        delete: tab.delete ?? null, hierarchy: tab.hierarchy ?? null,
        renameable_category: tab.renameable_category ?? null, in_use_confirm: tab.in_use_confirm ?? null,
        cascade_delete: tab.cascade_delete ?? null, references: tab.references ?? null,
        attributes: Array.isArray(tab.attributes) ? tab.attributes : null,
      })) : null,
      grid: json && Array.isArray(json.rows) ? {
        code: json.dictionary_code ?? null,
        movable: json.movable ?? null, nestable: json.nestable ?? null,
        rows: json.rows.map((row) => ({
          entry_id: row.entry_id, label: row.label, sequence: row.sequence,
          revision: row.revision, depth: row.depth ?? null, child_count: row.child_count ?? null,
          parent_entry_id: row.parent_entry_id ?? null, is_active: row.is_active ?? null,
          attributes: row.attributes ?? null, updated_by: row.updated_by ?? null,
          reference_count: row.reference_count ?? null, references_known: row.references_known ?? null,
        })),
      } : null,
      entry: typeof json?.entry_id === "string" ? entry(json) : null,
      entries: Array.isArray(json?.entries) ? json.entries.map((row) => row.entry_id) : null,
      deleted: json?.deleted ?? null,
      children_removed: Array.isArray(json?.children_removed) ? json.children_removed : null,
      detached_assignments: json?.detached_assignments ?? null,
      references: json?.references ?? null,
      preferences: typeof json?.wbs_category_name === "string" ? {
        wbs_category_name: json.wbs_category_name, revision: json.revision,
      } : null,
      events: Array.isArray(json?.events) ? json.events.map((event) => ({
        entity_kind: event.entity_kind ?? null, entity_id: event.entity_id ?? null,
        action: event.action ?? null, actor_id: event.actor_id ?? null,
      })) : null,
      resources: Array.isArray(json?.resources) ? json.resources.map((row) => {
        const item = row?.resource ?? row;
        return {
          resource_id: item?.resource_id ?? null, name: item?.name ?? null,
          unit_of_measure: item?.unit_of_measure ?? null, record_revision: item?.record_revision ?? null,
        };
      }) : null,
      resource: typeof json?.resource?.resource_id === "string" ? {
        resource_id: json.resource.resource_id, unit_of_measure: json.resource.unit_of_measure ?? null,
        record_revision: json.resource.record_revision ?? null,
      } : null,
    };
  })()`, { awaitPromise: true });
  (method === "GET" ? reads : writes).push({
    scenario: current, method, path, status: answer.status, code: answer.code,
  });
  return answer;
}

/** The category grid as the store keeps it, read through the same session. */
async function grid(page, code, search = "") {
  const query = search ? `?search=${encodeURIComponent(search)}` : "";
  const answer = await rest(page, "GET", `${GRID_API}/${code}${query}`);
  assert(answer.status === 200, `the ${code} grid read answered ${answer.status} ${answer.code}`);
  return answer.grid;
}

/** The requests the dialog itself issued since `since`. */
function wroteTo(since, suffix) {
  return netWrites.slice(since).filter((entry) => typeof entry.path === "string" && entry.path.endsWith(suffix));
}

function netWrite(since, suffix) {
  const hits = wroteTo(since, suffix);
  assert(hits.length > 0, `the dialog issued no ${suffix} request after the walk's mark`);
  return hits[hits.length - 1];
}

/** Read a captured request body back. `entry.body` is the artifact's 400-character quote and is
 *  what a failure message prints; the parse uses the whole postData, because a payload longer
 *  than the quote is cut mid-string and the truncation would fail the walk instead of the page. */
function parseBody(entry) {
  const raw = entry.bodyFull ?? entry.body ?? "{}";
  try {
    return JSON.parse(raw);
  } catch (error) {
    assert(false, `the dialog sent a body that is not JSON (${String(error).slice(0, 60)}): ${raw.slice(0, 200)}`);
    return {};
  }
}

/** Grid reads the panel made since `since`. */
function gridsSince(since) {
  return netReads.slice(since).filter((entry) => entry.path.includes("/categories/"));
}

/**
 * Wait for the panel's own reload of a category grid to answer.
 *
 * Every Categories write ends with the handler fetching the tabs or the grid again
 * (workspace-administration.ts:9131-9132, 9167) - and it does so after the ok notice is already on
 * screen, so a panel read taken the moment the notice lands still shows the pre-write rows. This row's
 * first local run measured exactly that and reported a saved value as vanished. The walk therefore
 * waits on the application's clock rather than a fixed sleep: the reload is a GET the panel itself
 * issues under the categories path, visible on the wire and absent from the harness's own probes
 * because those carry the witness header. One short beat follows the reply because the rows are
 * replaced when the promise resolves, not when the response arrives. The wait is bounded, so a write
 * that repaints nothing slows the walk by at most that bound instead of hanging it.
 */
const PANEL_SETTLE_MS = 8000;
const panelMarks = { writes: 0, reads: 0 };

async function settleAfterWrite() {
  const newest = netWrites[netWrites.length - 1] ?? null;
  const wroteSince = netWrites.length > panelMarks.writes;
  panelMarks.writes = netWrites.length;
  panelMarks.reads = netReads.length;
  if (!wroteSince || !newest) return null;
  const beganAt = Date.now();
  let hit = null;
  // The reload has to *follow* the write, which is what `seq` orders. Reading "any grid answer new
  // since the last panel read" settled the WBS restore on the first rename's reload and painted the
  // old tab label: two writes in a row leave one stale reload in `netReads` behind.
  while (Date.now() - beganAt < PANEL_SETTLE_MS) {
    hit = netReads.find((entry) => entry.seq > newest.seq && entry.path.startsWith(GRID_API)) ?? null;
    if (hit) break;
    await sleep(200);
  }
  const record = {
    scenario: current, reloaded: hit ? hit.path : null, status: hit ? hit.status : null,
    waitedMs: Date.now() - beganAt, settled: Boolean(hit),
  };
  settles.push(record);
  if (hit) await sleep(600); // the reply lands one beat before the rows are replaced
  return record;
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

/**
 * The rail's language control, pinned with retries.
 *
 * `pinWorkspaceLanguage` takes one shot at `select[data-workspace-language]`: it assigns the value,
 * reads it back, and throws if the control refused. Every boot this row probed accepted "en" on the
 * first shot, so the retry is insurance against a slow one rather than a measured repair - what it
 * buys is that a single refused beat cannot end a CI run, and the report carries how many beats the
 * pin needed.
 */
async function pinLanguage(page, locale) {
  const startedAt = Date.now();
  const refusals = [];
  for (let attempt = 0; attempt < 24; attempt += 1) {
    try {
      await pinWorkspaceLanguage(page, locale);
      return { attempts: attempt, ms: Date.now() - startedAt, lastRefusal: refusals.slice(-1)[0] ?? null };
    } catch (error) {
      refusals.push(String(error && error.message ? error.message : error).slice(0, 120));
      await sleep(500);
    }
  }
  throw new Error(`pinLanguage(${locale}): the rail refused the locale for 12s: ${refusals.slice(-1)[0]}`);
}

/** Administration > Categories, ending on the Admin Categories tab. */
async function openCategories(page, locale = "en") {
  await page.navigate(`${baseUrl}/app?view=live`, "form", "workspace reload");
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
  await sleep(900);
  const pinned = await pinLanguage(page, locale);
  // A little settle after the pin. It is not what decides the landing tab - the shell replaces the
  // window's host node on its own schedule for seconds after the click, see the counter below - but a
  // click issued while the locale repaint is still in flight joins that storm, and the walk has
  // nothing to read until it ends.
  await sleep(3000);
  // Count how many times the shell hands the administration window a fresh host node. The panel
  // mounts once per node (`workspace-administration.ts:4835` returns early for a mounted one) and
  // `main.ts:8232-8233` clears the command's tab handover at that mount, so a node that arrives after
  // the first one paints the default tab. Measured across eight boots: the node was replaced up to
  // six times in the first 2.1 s, the window settled on Dictionaries six times and on Preferences
  // twice, and its body took 0.4 s to 2.1 s to appear at all.
  await page.evaluate(`(() => {
    window.__row95Mounts = 0;
    const bump = () => {
      const host = document.querySelector("[data-administration-page]");
      if (host && host.dataset.row95Counted !== "1") {
        host.dataset.row95Counted = "1";
        window.__row95Mounts += 1;
      }
    };
    const observer = new MutationObserver(bump);
    observer.observe(document.body, { childList: true, subtree: true });
    window.__row95MountsStop = () => observer.disconnect();
    bump();
    return true;
  })()`);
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
      const item = document.querySelector('[data-desktop-command="admin.categories"]');
      if (!item || item.disabled || !item.getClientRects().length) return false;
      item.click();
      return true;
    })()`);
    if (!clicked) await sleep(200);
  }
  assert(clicked, "Administration > Categories is missing, hidden or disabled");
  await page.waitFor(
    'Boolean(document.querySelector("[data-administration-page] [data-admin-body]"))',
    "the administration window's body",
    90000,
  );
  // p. 43 lands the operator on the Categories surface. Which administration tab the window opens on
  // is the race described above, so the walk waits for the paint to stop moving, records where it
  // stopped, and asserts the two readings that must agree however it lands: one tab marked selected,
  // and that tab being the one the body itself reports.
  const readLanding = `(() => {
    const body = document.querySelector("[data-administration-page] [data-admin-body]");
    const active = [...document.querySelectorAll("[data-administration-page] [data-admin-tab]")]
      .filter((tab) => tab.getAttribute("aria-selected") === "true")
      .map((tab) => tab.getAttribute("data-admin-tab"));
    return { active, bodyTab: body?.dataset?.adminActiveTab ?? null,
      offered: [...document.querySelectorAll("[data-administration-page] [data-admin-tab]")]
        .map((tab) => tab.getAttribute("data-admin-tab")) };
  })()`;
  const beganAt = Date.now();
  const timeline = [];
  let landed = { active: [], bodyTab: null, offered: [] };
  let steady = 0;
  for (let attempt = 0; attempt < 60; attempt += 1) {
    const now = await page.evaluate(readLanding);
    if (now.bodyTab !== landed.bodyTab) timeline.push({ ms: Date.now() - beganAt, tab: now.bodyTab });
    steady = now.bodyTab && now.bodyTab === landed.bodyTab ? steady + 1 : 0;
    landed = now;
    if (steady >= 5) break;
    await sleep(400);
  }
  const mounts = await page.evaluate("Number(window.__row95Mounts ?? 0)");
  await page.evaluate("window.__row95MountsStop?.()");
  assert(landed.bodyTab, `the window opened with no administration body to read: ${JSON.stringify(landed)}`);
  assert(landed.active.length === 1, `no tab, or more than one, is marked selected: ${JSON.stringify(landed)}`);
  assert(landed.active[0] === landed.bodyTab,
    `the strip marks ${JSON.stringify(landed.active[0])} while the body reports ${JSON.stringify(landed.bodyTab)}`);
  assert(landed.offered.includes("categories"), `the window's own tab strip has no Categories tab: ${landed.offered.join(",")}`);
  assert(mounts >= 1, `the shell never mounted the administration window: ${JSON.stringify({ mounts, landed })}`);
  await page.click('[data-administration-page] [data-admin-tab="categories"]');
  await page.waitFor(
    'document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab === "categories"',
    "the Admin Categories tab to be the active one",
    60000,
  );
  await page.waitFor(
    'Boolean(document.querySelector("[data-admin-category-tabs]")) || Boolean(document.querySelector("[data-admin-category-error]"))',
    "the category strip or its failure notice",
    40000,
  );
  const broken = await page.evaluate('document.querySelector("[data-admin-category-error]")?.textContent ?? ""');
  assert(!broken, `the served Categories panel reports ${JSON.stringify(broken)}`);
  // The tab's first grid read is its own request; wait for it to answer before the walk
  // reads the strip, or scenario 01 would judge a tab that had not been painted yet.
  await page.waitFor(
    `(() => {
      const body = document.querySelector("[data-administration-page] [data-admin-body]");
      if (body?.dataset.adminActiveTab !== "categories") return false;
      if (document.querySelector("[data-admin-category-error]")) return true;
      return Boolean(document.querySelector("[data-admin-category-grid]"))
        || Boolean(document.querySelector("[data-admin-category-empty]"));
    })()`,
    "the first category's grid or its empty notice",
    40000,
  );
  await sleep(600);
  return { ...landed, pinned, mounts, timeline, settledAfterMs: Date.now() - beganAt };
}

/**
 * Bring the window back to the Categories tab, and report how long that took.
 *
 * `openCategories` proves the strip painted once. The shell can still replace the host after that -
 * the same remounts the landing measurement recorded - and a replacement that arrives after the tab
 * handover was consumed (main.ts:8232-8233) paints the default tab, which erases every
 * `[data-admin-cat-tab]` node the walk is standing on. Clicking the window's own Categories tab again
 * is what an operator does next; the walk needs the same recovery so a beat of shell churn reads as a
 * recovered repaint rather than as a dialog that lost its behaviour. The count is recorded, never
 * assumed: a walk that needed no recovery says so.
 */
async function holdCategories(page, limit = 16) {
  const beganAt = Date.now();
  for (let beat = 0; beat < limit; beat += 1) {
    const state = await page.evaluate(`(() => {
      const body = document.querySelector("[data-administration-page] [data-admin-body]");
      return {
        tab: body?.dataset?.adminActiveTab ?? null,
        strip: document.querySelectorAll("[data-admin-cat-tab]").length,
        button: Boolean(document.querySelector('[data-administration-page] [data-admin-tab="categories"]')),
        error: document.querySelector("[data-admin-category-error]")?.textContent?.replace(/\\s+/g, " ").trim() ?? null,
      };
    })()`);
    if (state.error) throw new Error(`the served Categories panel reports ${JSON.stringify(state.error)}`);
    if (state.tab === "categories" && state.strip > 0) {
      const record = { scenario: current, beats: beat, landedOn: state.tab, ms: Date.now() - beganAt };
      if (beat > 0) holds.push(record);
      return record;
    }
    assert(state.button, `the administration window lost its own Categories tab: ${JSON.stringify(state)}`);
    await page.click('[data-administration-page] [data-admin-tab="categories"]');
    await sleep(350);
  }
  throw new Error(`holdCategories: the Categories tab never held across ${limit} beats`);
}

/** Switch the strip to another category and wait for that grid to arrive. */
async function pickCategoryTab(page, code) {
  const mark = netReads.length;
  let recoveries = 0;
  for (let attempt = 0; attempt < 4; attempt += 1) {
    const held = await holdCategories(page);
    recoveries += held.beats;
    const clicked = await page.evaluate(`(() => {
      const tab = document.querySelector('[data-admin-cat-tab="${code}"]');
      if (!tab) return false;
      tab.click();
      return true;
    })()`);
    if (!clicked) continue; // a render took the strip away between the count and the click
    let painted = false;
    try {
      await page.waitFor(
        `(() => {
          const active = document.querySelector('[data-admin-cat-tab="${code}"]');
          if (active?.getAttribute("aria-selected") !== "true") return false;
          return Boolean(document.querySelector("[data-admin-category-grid]"))
            || Boolean(document.querySelector("[data-admin-category-empty]"));
        })()`,
        `the ${code} grid to paint`,
        40000,
      );
      painted = true;
    } catch {
      continue; // the shell moved the window mid-read; the next attempt walks back in through the tab strip
    }
    if (!painted) continue;
    await sleep(500);
    const still = await page.evaluate(
      `document.querySelector('[data-admin-cat-tab="${code}"]')?.getAttribute("aria-selected") === "true"`,
    );
    if (still) return { mark, recoveries, attempts: attempt };
  }
  throw new Error(`pickCategoryTab(${code}): the strip refused to hold that tab across four entries`);
}

/** The dialog as the operator sees it, read from the controls rather than the state. */
async function readCategoriesPanel(page) {
  await settleAfterWrite();
  return page.evaluate(`(() => {
    const txt = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const strip = [...document.querySelectorAll("[data-admin-cat-tab]")];
    const form = document.querySelector("[data-admin-cat-form]");
    const field = (named) => form?.querySelector('[name="' + named + '"]');
    const wbs = document.querySelector("[data-admin-wbs-form]");
    const confirm = document.querySelector("p[data-admin-cat-confirm]");
    return {
      tabs: strip.map((tab) => ({
        code: tab.getAttribute("data-admin-cat-tab"), text: txt(tab),
        selected: tab.getAttribute("aria-selected") === "true", active: tab.classList.contains("is-active"),
      })),
      grid: Boolean(document.querySelector("[data-admin-category-grid]")),
      empty: txt(document.querySelector("[data-admin-category-empty]")),
      error: txt(document.querySelector("[data-admin-category-error]")),
      heads: [...document.querySelectorAll("[data-admin-category-grid] thead th")].map(txt),
      rows: [...document.querySelectorAll("[data-admin-cat-row]")].map((row) => ({
        entry: row.getAttribute("data-entry"), revision: row.getAttribute("data-revision"),
        children: row.getAttribute("data-children"), refs: row.getAttribute("data-refs"),
        // The painted column, read apart from the row attribute above: the attribute is on every
        // row whatever the header does, so only the cell proves the In use column reached the page.
        refCell: row.querySelector("[data-admin-cat-refs]") ? txt(row.querySelector("[data-admin-cat-refs]")) : null,
        indent: row.getAttribute("style") ?? "",
        cells: [...row.querySelectorAll("td")].map(txt),
        moves: [...row.querySelectorAll("[data-admin-cat-move]")].map((button) => ({
          direction: button.getAttribute("data-admin-cat-move"), text: txt(button), disabled: button.disabled,
        })),
        rename: Boolean(row.querySelector("[data-admin-cat-edit]")),
        deletable: Boolean(row.querySelector("[data-admin-cat-delete]")),
        boxes: [...row.querySelectorAll("[data-admin-cat-attr]")].map((box) => ({
          name: box.getAttribute("data-attr-name"), checked: box.checked, disabled: box.disabled,
          revision: box.getAttribute("data-attr-revision"), entry: box.getAttribute("data-admin-cat-entry"),
        })),
      })),
      count: txt(document.querySelector("[data-admin-cat-count]")),
      searchValue: document.querySelector('[name="admin-cat-search"]')?.value ?? null,
      noticeState: document.querySelector("[data-admin-notice]")?.dataset.state ?? null,
      noticeText: txt(document.querySelector("[data-admin-notice]")),
      footer: [...document.querySelectorAll("[data-administration-page] .cp-register-notice")].map(txt).join(" | "),
      formOpen: Boolean(form),
      mode: form ? txt(form.querySelector("button[type=submit]")) : null,
      entryIdValue: field("admin-cat-entry-id")?.value ?? null,
      entryIdReadonly: field("admin-cat-entry-id")?.hasAttribute("readonly") ?? null,
      labelValue: field("admin-cat-label")?.value ?? null,
      submitDisabled: form?.querySelector("button[type=submit]")?.disabled === true,
      draftBoxes: [...document.querySelectorAll("[data-draft-attr]")].map((box) => ({
        name: box.getAttribute("data-draft-attr"), checked: box.checked,
      })),
      wbsForm: Boolean(wbs),
      wbsValue: wbs?.querySelector('[name="admin-wbs-name"]')?.value ?? null,
      confirmText: txt(confirm),
      confirmYes: Boolean(confirm?.querySelector('[data-admin-cat-confirm="yes"]')),
      confirmNo: Boolean(confirm?.querySelector('[data-admin-cat-confirm="no"]')),
    };
  })()`);
}

async function setCategoryField(page, name, value) {
  const typed = await page.evaluate(`(() => {
    const input = document.querySelector('[data-admin-cat-form] [name="${name}"]');
    if (!input || input.disabled || input.readOnly) return false;
    input.value = ${JSON.stringify(value)};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(typed, `${name} is missing, disabled or readonly in the served Categories form`);
  await sleep(220);
}

async function pressCategorySubmit(page) {
  const clicked = await page.evaluate(`(() => {
    const submit = document.querySelector('[data-admin-cat-form] button[type=submit]');
    if (!submit || submit.disabled) return false;
    submit.click();
    return true;
  })()`);
  assert(clicked, "the Categories value form could not be submitted (missing or disabled)");
  await sleep(1700);
}

/** Add one value through the dialog's own form, ending on the painted grid. */
async function addValue(page, entryId, label) {
  const mark = netWrites.length;
  await setCategoryField(page, "admin-cat-entry-id", entryId);
  await setCategoryField(page, "admin-cat-label", label);
  await pressCategorySubmit(page);
  return mark;
}

/** Retype the filter box, which is the dialog's own way of re-reading the grid. */
async function searchGrid(page, value) {
  const mark = netReads.length;
  const typed = await page.evaluate(`(() => {
    const input = document.querySelector('[name="admin-cat-search"]');
    if (!input) return false;
    input.value = ${JSON.stringify(value)};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(typed, "the Categories search field is missing from the served dialog");
  await sleep(1600);
  return mark;
}

/**
 * Click one of the tab's own buttons, waiting for it to exist.
 *
 * The row a write just minted is not on the page when the reply lands; it appears when the handler's
 * own reload paints (workspace-administration.ts:9131-9132). So the walk first lets any pending write
 * settle, then gives the control up to eight beats to appear, which is what an operator waiting for the
 * grid to repaint would do. A button that stays absent past that window is reported as the served
 * dialog not offering it - the honest reading, since the selector is the dialog's own stamp.
 */
async function clickCategoryControl(page, selector, label) {
  await settleAfterWrite();
  let clicked = false;
  for (let beat = 0; beat < 20 && !clicked; beat += 1) {
    clicked = await page.evaluate(`(() => {
      const node = document.querySelector(${JSON.stringify(selector)});
      if (!node || node.disabled) return false;
      node.click();
      return true;
    })()`);
    if (!clicked) await sleep(400);
  }
  assert(clicked, `${label} (${selector}) is missing or disabled in the served dialog`);
  await sleep(1600);
}

/** The panel repaints the whole tab on every reply, so count repaints as a clock. */
async function startNoticeClock(page) {
  await page.waitFor(`(() => {
    if (window.__row95Notices !== undefined) return true;
    const host = document.querySelector("[data-admin-body]")?.parentElement;
    if (!host) return false;
    window.__row95Notices = 0;
    new MutationObserver(() => { window.__row95Notices += 1; }).observe(host, { childList: true });
    return true;
  })()`, "a repaint clock on the administration panel", 20000);
}

function noticeTick(page) {
  return page.evaluate("Number(window.__row95Notices ?? 0)");
}

async function readNotice(page) {
  return page.evaluate(`(() => {
    const node = document.querySelector("[data-admin-notice]");
    return { state: node?.dataset?.state ?? null, text: (node?.textContent ?? "").replace(/\\s+/g, " ").trim() };
  })()`);
}

/** Wait for the notice this write painted, after a repaint the write caused. */
async function waitNoticeWritten(page, state, pattern, tick, effect = "true") {
  await page.waitFor(
    `(() => {
      const node = document.querySelector("[data-admin-notice]");
      if (!node || node.dataset.state !== ${JSON.stringify(state)}) return false;
      const text = (node.textContent ?? "").replace(/\\s+/g, " ").trim();
      if (Number(window.__row95Notices ?? 0) <= ${tick}) return false;
      if (!(${effect})) return false;
      return new RegExp(${JSON.stringify(pattern)}, "i").test(text);
    })()`,
    `the ${state} notice matching ${pattern}`,
    45000,
  );
  const seen = await readNotice(page);
  writes.push({ scenario: current, state, pattern, text: seen.text });
  return seen.text;
}

/** Wait for the inline paragraph p. 44/49/51 describe as a message that prompts. */
async function waitConfirm(page, pattern) {
  await page.waitFor(
    `(() => {
      const node = document.querySelector("p[data-admin-cat-confirm]");
      if (!node) return false;
      return new RegExp(${JSON.stringify(pattern)}, "i").test((node.textContent ?? "").replace(/\\s+/g, " "));
    })()`,
    `the inline confirmation matching ${pattern}`,
    20000,
  );
  const panel = await readCategoriesPanel(page);
  writes.push({ scenario: current, confirm: panel.confirmText });
  return panel;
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
      query: url.split("?")[1] ?? "",
      scenario: current,
      witness: lower["x-cubi-witness"] !== undefined,
      idempotencyKey: lower["idempotency-key"] ?? null,
      body: typeof request.postData === "string" ? request.postData.slice(0, 400) : null,
      // The artifact quotes 400 characters, but a body the walk has to read back - the
      // preferences payload the WBS rename sends is longer than that - is parsed whole, or the
      // truncation itself becomes the failure ("Unterminated string in JSON at position 400").
      bodyFull: typeof request.postData === "string" ? request.postData : null,
    });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    const status = params.response?.status ?? 0;
    const seen = inFlight.get(params.requestId);
    if (seen && !seen.witness) {
      // One arrival order for both lists, so "the reload that follows this write" is a question the
      // harness can actually answer rather than one it guesses from list lengths.
      const seq = (eventSeq += 1);
      if (seen.method === "GET") netReads.push({ ...seen, status, seq });
      if (seen.method !== "GET" && seen.method !== "HEAD") netWrites.push({ ...seen, status, seq });
    }
    if (seen && seen.method !== "GET") inFlight.delete(params.requestId);
    if (!url.includes("/api/") || status < 400) return;
    apiFailures.push({
      scenario: seen?.scenario ?? current, status,
      method: seen?.method ?? "?", url: url.replace(baseUrl, "").split("?")[0],
    });
  });
  page.cdp.on("Network.loadingFailed", (params) => {
    inFlight.delete(params.requestId);
  });

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
    await loginAs(page, ADMIN);
    const opened = await openCategories(page);
    await startNoticeClock(page);

    const opening = await rest(page, "GET", GRID_API);
    assert(opening.status === 200, `the tabs read answers ${opening.status} ${opening.code}`);
    assert(opening.contract_version === "p6-administration-api.v1", `contract ${opening.contract_version}`);
    const created = [];   // "<code>/<entry_id>" this walk stored and has not yet removed
    const resources = []; // resource ids this walk minted and has not yet removed
    // Append-only, because the cleanup below drains the two lists above: an artifact that publishes
    // them after the walk is finished reads "nothing was created" for a run that minted ten things.
    // Every push into `created` or `resources` goes through `recordMint`, so this is the ledger the
    // register quotes and the count the scenario assertions claim.
    const mintedLedger = [];
    const recordMint = (list, ...items) => {
      mintedLedger.push(...items);
      list.push(...items);
    };

    report = {
      contract: "cubi-admin-categories-v26.v1",
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      helpAuthority: {
        dialog: "G57530-01 §5 pp. 43-51 (Choose Admin, Admin Categories, then one procedure per tab)",
        privilegeBoxes: "p. 43 Add/Edit/Delete Categories + p. 61 global.add_edit_delete_categories; the WBS rename is a preferences write and also needs p. 66 global.edit_admin_preferences (administration_api.py:96-97, workspace-administration.ts:1717-1729)",
        yesIsNotAModal: 'pp. 44, 46, 47, 48, 49, 50, 51 all say "Click Yes"; the served dialog answers with p[data-admin-cat-confirm] and only for cascade (p. 49) and in-use (p. 51), decided from the grid it already holds (:7332-7346)',
        ordering: "p. 44 Tip Shift Up/Down for the flat tabs; p. 49 adds Shift Right/Left for Risk Categories only",
        identity: "p. 45 Note + pp. 47-50 Tips: a rename reaches every assignment, the value keeps its identity",
        detach: "p. 51 Note: the in-use unit is deleted from the resource, the resource remains",
        silentOn: "no tab count, no nesting depth limit, no double-submit rule, no keyboard-only rename",
      },
      menuLandedOn: opened,
      tabsAnswer: opening.tabs,
      createdDuringRun: created,
      shellHolds: holds,
      repaintWaits: settles,
      // The shared gate needs these three arrays to exist before it can attribute them, and
      // `ci-witness-verdict.mjs` counts every entry left in them as a reason to refuse the artifact.
      apiFailures,
      exceptions,
      consoleErrors,
      nativeDialogs: dialogs,
      // The panel's own traffic is published in the `finally`, not here. The capture lists are live
      // arrays, so a bare reference stays honest, but a `.map()` inside this literal would snapshot
      // them while only the preview-open POST existed and the artifact would claim the walk wrote
      // twice.
    };

    await scenario("01", "the strip paints the ten categories Help names, one click past the menu's own tab", async () => {
      const held = await holdCategories(page);
      const panel = await readCategoriesPanel(page);
      assert(panel.tabs.length === TAB_CODES.length, `the strip offered ${panel.tabs.length} tabs: ${panel.tabs.map((tab) => tab.code).join(",")}`);
      assert(panel.tabs.map((tab) => tab.code).join(",") === TAB_CODES.join(","), panel.tabs.map((tab) => tab.code).join(","));
      assert(panel.tabs.filter((tab) => tab.selected).length === 1, "the first paint marks no tab, or more than one, as selected");
      assert(panel.grid || panel.empty, `the first category painted neither a grid nor an empty notice: ${JSON.stringify({ count: panel.count, error: panel.error, notice: panel.noticeText })}`);
      assert(panel.rows.length > 0 || panel.empty, "neither rows nor the empty notice arrived");
      assert(panel.count.includes("values"), `the count strip reads ${JSON.stringify(panel.count)}`);
      // p. 45: the WBS tab carries the preference's own name, not a catalogue label.
      const wbs = opening.tabs.find((tab) => tab.code === "wbs_category");
      assert(wbs.en === WBS_DEFAULT || wbs.en === "WBS Category", `the WBS tab reads ${JSON.stringify(wbs.en)}`);
      assert(panel.footer.includes("Values keep their identity"), `the tab's own sentence is missing: ${JSON.stringify(panel.footer)}`);
      assert(panel.searchValue === "", `the search field starts as ${JSON.stringify(panel.searchValue)}`);
      // Where the command actually landed is recorded, not asserted. The handover is read at whichever mount
      // first finds the host (main.ts:8232-8233) and the shell can replace that host a beat later, and a host
      // already open restores from localStorage instead of remounting (main.ts:913-934) - so the landing tab
      // is a measured quantity with two observed values. What is asserted is that it is a coherent one: a tab
      // the window's own strip offers, which the strip marks selected, and which the body reports.
      assert(opened.offered.includes(opened.bodyTab), `the body reads ${JSON.stringify(opened.bodyTab)}, which its own strip does not offer: ${opened.offered.join(",")}`);
      assert(dialogs.length === 0, `opening the dialog raised a modal: ${JSON.stringify(dialogs)}`);
      await capture(page, "01-category-strip");
      return {
        tabs: panel.tabs.map((tab) => tab.code), selected: panel.tabs.filter((tab) => tab.selected).map((tab) => tab.code),
        menuSelected: opened.active, rowsFirstTab: panel.rows.length, count: panel.count, wbsTabLabel: wbs.en,
        landBeats: opened.settledAfterMs, mountCount: opened.mounts, holdBeats: held.beats,
      };
    });

    await scenario("02", "p. 44 Add: the dialog's own form stores a value under a key it minted", async () => {
      await pickCategoryTab(page, "baseline_type");
      const before = await grid(page, "baseline_type");
      const mark = netWrites.length;
      const entryId = `${PREFIX}BT`;
      const label = `Row 95 baseline ${SHORT}`;
      const tick = await noticeTick(page);
      await addValue(page, entryId, label);
      const said = await waitNoticeWritten(page, "ok", "Category value saved", tick);
      // The notice is painted before the handler's own grid reload answers, so readCategoriesPanel
      // waits for that reload on the wire before it judges the rows (see settleAfterWrite above).
      const panel = await readCategoriesPanel(page);
      // The collapse this row found and fixed: a grid reply whose rows do not name their contract
      // makes the panel parse, refuse, and paint its failure notice instead of any values at all.
      assert(!panel.error, `the tab collapsed to its own failure notice: ${JSON.stringify(panel.error)}`);
      const row = panel.rows.find((item) => item.entry === entryId);
      assert(row, `the new value is not on the painted grid: ${JSON.stringify({ painted: panel.rows.map((item) => item.entry), count: panel.count, error: panel.error })}`);
      assert(row.revision === "1", `a fresh value answers revision ${row.revision}`);
      assert(row.cells.some((cell) => cell.includes(label)), `the row reads ${JSON.stringify(row.cells)}`);
      assert(row.rename && row.deletable, "the new row carries no Rename or Delete button");
      assert(row.moves.map((button) => button.direction).join(",") === "up,down",
        `the flat tab offered ${JSON.stringify(row.moves.map((button) => button.direction))}`);
      // The write the panel chose, and the key it generated for it.
      const post = netWrite(mark, "/administration/dictionaries");
      assert(post.method === "POST", `the create sent ${post.method}`);
      assert(typeof post.idempotencyKey === "string" && post.idempotencyKey.startsWith("cat-"),
        `the create carried Idempotency-Key ${JSON.stringify(post.idempotencyKey)}`);
      const sent = parseBody(post);
      assert(sent.dictionary_code === "baseline_type" && sent.entry_id === entryId, post.body);
      assert(sent.expected_revision === undefined, `a create should not name a revision: ${post.body}`);
      assert(sent.parent_entry_id === null, `a value added from the dialog is nested under ${JSON.stringify(sent.parent_entry_id)}`);
      const stored = await grid(page, "baseline_type");
      assert(stored.rows.length === before.rows.length + 1, `the grid went from ${before.rows.length} to ${stored.rows.length}`);
      const fresh = stored.rows.find((item) => item.entry_id === entryId);
      assert(fresh.sequence >= 1, "the new value did not take the next sequence");
      assert(fresh.updated_by === "preview-admin", `the row was written by ${JSON.stringify(fresh.updated_by)}`);
      // The seam this row fixes, named in the artifact rather than only in the paint: the panel parses
      // each grid row with the entry parser, which refuses a row that does not name the contract it
      // answers (workspace-administration.ts:1123-1125), so the reply is read raw here and every row's
      // own stamp is recorded. Before this row's change the envelope was stamped and the rows were not,
      // and the tab painted "Admin Categories are not available (INVALID_ADMIN_CATEGORY_GRID)".
      const raw = await page.evaluate(`(async () => {
        const response = await fetch(${JSON.stringify(`${GRID_API}/baseline_type`)}, {
          headers: { "X-Cubi-Witness": "row95" }, credentials: "same-origin",
        });
        const json = await response.json();
        return {
          status: response.status,
          envelope: json.contract_version ?? null,
          rowContracts: (Array.isArray(json.rows) ? json.rows : []).map((row) => row.contract_version ?? null),
        };
      })()`, { awaitPromise: true });
      assert(raw.status === 200, `the raw grid read answered ${raw.status}`);
      assert(raw.rowContracts.length > 0, `the grid reply carries no rows to stamp: ${JSON.stringify(raw)}`);
      assert(raw.rowContracts.every((named) => named === raw.envelope),
        `a grid row that names no contract blanks the tab: ${JSON.stringify(raw)}`);
      recordMint(created, `baseline_type/${entryId}`);
      await capture(page, "02-value-added");
      return {
        entryId, label, notice: said, revision: row.revision, verb: post.method,
        idempotencyKeyPrefix: post.idempotencyKey.slice(0, 4), bodyKeys: Object.keys(sent).sort(),
        moves: row.moves.map((button) => button.direction),
        rowsBefore: before.rows.length, rowsAfter: stored.rows.length, sequence: fresh.sequence,
        rowContractStamps: raw.rowContracts.length, gridContract: raw.envelope,
      };
    });

    await scenario("03", "p. 44 Tip: Shift Up moves the value in the list and the reply repaints it", async () => {
      const entryId = `${PREFIX}B2`;
      const mark = netWrites.length;
      const addTick = await noticeTick(page);
      await addValue(page, entryId, `Row 95 second ${SHORT}`);
      // The second value is proven on the tab before the walk asks to move it, so a move that
      // disappears cannot be mistaken for a reorder that never happened.
      await waitNoticeWritten(page, "ok", "Category value saved", addTick);
      recordMint(created, `baseline_type/${entryId}`);
      const firstOrder = (await grid(page, "baseline_type")).rows.map((row) => row.entry_id);
      const tick = await noticeTick(page);
      await clickCategoryControl(page, `[data-admin-cat-move="up"][data-admin-cat-entry="${entryId}"]`, "Shift Up");
      const said = await waitNoticeWritten(page, "ok", "Value moved up", tick);
      const panel = await readCategoriesPanel(page);
      const now = panel.rows.map((row) => row.entry);
      assert(now.indexOf(entryId) === 0, `Shift Up left the value at ${now.indexOf(entryId)} of ${now.join(",")}`);
      const move = netWrite(mark, `/dictionaries/baseline_type/${entryId}/move`);
      assert(move.method === "POST", `the reorder sent ${move.method}`);
      assert(parseBody(move).direction === "up", move.body);
      // The grid came back from the panel's own reload rather than a local splice.
      const reloaded = gridsSince(mark).filter((entry) => entry.path.endsWith("/baseline_type"));
      assert(reloaded.length > 0, "the dialog did not re-read the grid after the reorder");
      // A swap spends one revision on every row whose number it changes, and §5 pp.44-51 say
      // nothing about that cost. Both values here came from the panel's own Add, so they are
      // numbered 1 and 2; moving the second one up renumbers both, and both answer revision 2.
      // The wire leg shows the other shape of the same rule: where two values share a number,
      // the move renumbers one and only that one is spent (tests/test_admin_categories_v26_wire.py::
      // test_the_write_answer_names_the_actor_the_route_used).
      const stored = await grid(page, "baseline_type");
      const after = stored.rows.find((row) => row.entry_id === entryId);
      const displaced = stored.rows.find((row) => row.entry_id === `${PREFIX}BT`);
      assert(Number(after.revision) === 2, `a renumbered row answered revision ${after.revision}`);
      assert(Number(displaced.revision) === 2, `the row it passed answered revision ${displaced.revision}`);
      assert(Number(after.sequence) === 1 && Number(displaced.sequence) === 2,
        `the stored order reads ${JSON.stringify(stored.rows.map((row) => [row.entry_id, row.sequence]))}`);
      await capture(page, "03-shift-up");
      return {
        orderBefore: firstOrder, orderAfter: now, notice: said, verb: `${move.method} move`,
        movedRevision: after.revision, displacedRevision: displaced.revision,
        displacedSequence: displaced.sequence, movedSequence: after.sequence,
      };
    });

    await scenario("04", "p. 49 Risk Categories: Shift Right nests and the delete asks about the children", async () => {
      await pickCategoryTab(page, "risk_category");
      const parent = `${PREFIX}RP`;
      const child = `${PREFIX}RC`;
      const parentLabel = `Row 95 parent ${SHORT}`;
      await addValue(page, parent, parentLabel);
      await addValue(page, child, `Row 95 child ${SHORT}`);
      recordMint(created, `risk_category/${parent}`, `risk_category/${child}`);
      const before = await readCategoriesPanel(page);
      const flat = before.rows.find((row) => row.entry === child);
      assert(flat.moves.map((button) => button.direction).join(",") === "up,down,right,left",
        `the risk row offers ${JSON.stringify(flat.moves.map((button) => button.direction))}`);
      assert(flat.indent === "padding-inline-start:0px", `a fresh risk row starts at ${flat.indent}`);
      await clickCategoryControl(page, `[data-admin-cat-move="right"][data-admin-cat-entry="${child}"]`, "Shift Right");
      const nested = await readCategoriesPanel(page);
      const row = nested.rows.find((item) => item.entry === child);
      assert(row.indent === "padding-inline-start:14px", `the nested row reads ${row.indent}`);
      assert(nested.rows.find((item) => item.entry === parent).children === "1", "the parent reports no child");
      const storedChild = await rest(page, "GET", `${DICT_API}/risk_category/${child}`);
      assert(storedChild.entry.parent_entry_id === parent, `the store keeps parent ${JSON.stringify(storedChild.entry.parent_entry_id)}`);
      // p. 49 Note: deleting the parent deletes the children, and the dialog asks first.
      const mark = netWrites.length;
      const dialogsBefore = dialogs.length;
      await clickCategoryControl(page, `[data-admin-cat-delete="${parent}"]`, "the parent's Delete");
      const asked = await waitConfirm(page, "deletes all its children");
      assert(asked.confirmYes && asked.confirmNo, "the prompt has no Yes/No pair");
      assert(asked.confirmText.includes(parentLabel), `the prompt does not name the value: ${asked.confirmText}`);
      assert(wroteTo(mark, `/dictionaries/risk_category/${parent}`).length === 0,
        "the Delete request went out before the operator answered");
      await capture(page, "04-child-prompt");
      // "No" closes the prompt and writes nothing (Help only describes the Yes path).
      const tickNo = await noticeTick(page);
      await clickCategoryControl(page, '[data-admin-cat-confirm="no"]', "the prompt's No button");
      assert((await noticeTick(page)) > tickNo, "the prompt did not repaint the tab");
      const still = await readCategoriesPanel(page);
      assert(still.rows.some((item) => item.entry === parent), "answering No deleted the parent anyway");
      assert(!still.confirmText, "the prompt stayed on the tab after No");
      assert(wroteTo(mark, `/dictionaries/risk_category/${parent}`).length === 0, "No still issued the DELETE");
      // "Yes" carries the cascade flag and the reply lists what went with it.
      await clickCategoryControl(page, `[data-admin-cat-delete="${parent}"]`, "the parent's Delete again");
      await waitConfirm(page, "deletes all its children");
      const tickYes = await noticeTick(page);
      await clickCategoryControl(page, '[data-admin-cat-confirm="yes"]', "the prompt's Yes button");
      const said = await waitNoticeWritten(page, "ok", "Category value deleted", tickYes);
      assert(said.includes("children removed"), `the reply sentence is ${JSON.stringify(said)}`);
      const del = netWrite(mark, `/dictionaries/risk_category/${parent}`);
      assert(del.method === "DELETE", `the cascade used ${del.method}`);
      const flags = parseBody(del);
      assert(flags.cascade_children === true, `the Yes answer did not carry the cascade flag: ${del.body}`);
      assert(typeof flags.expected_revision === "number", `the delete arrived without a revision: ${del.body}`);
      const left = await grid(page, "risk_category");
      assert(!left.rows.some((item) => item.entry_id === parent || item.entry_id === child),
        `the cascade left ${left.rows.map((item) => item.entry_id).join(",")}`);
      created.splice(created.indexOf(`risk_category/${parent}`), 1);
      created.splice(created.indexOf(`risk_category/${child}`), 1);
      assert(dialogs.length === dialogsBefore, `a native dialog interrupted the cascade: ${JSON.stringify(dialogs.slice(dialogsBefore))}`);
      await capture(page, "05-cascade-done");
      return {
        moves: flat.moves.map((button) => button.direction), nestedIndent: row.indent, parentChildren: "1",
        promptText: asked.confirmText.slice(0, 150), wroteBeforeAnswer: false, wroteOnNo: false,
        yesBodyKeys: Object.keys(flags).sort(), notice: said, rowsLeft: left.rows.length, nativeDialogs: dialogs.length,
      };
    });

    await scenario("05", "p. 51 Units of Measure: an in-use unit prompts, detaches, and the resource stays", async () => {
      await pickCategoryTab(page, "unit_of_measure");
      const unit = `${PREFIX}UM`;
      const resourceId = `r95${SHORT}`;
      await addValue(page, unit, `Row 95 unit ${SHORT}`);
      recordMint(created, `unit_of_measure/${unit}`);
      const minted = await rest(page, "POST", RESOURCES_API, {
        resource_id: resourceId, name: `Row 95 cement ${SHORT}`, resource_type: "material", unit_of_measure: unit,
      });
      assert(minted.status === 200, `the resource write answered ${minted.status} ${minted.code}`);
      recordMint(resources, resourceId);
      await searchGrid(page, "");
      const inUse = await grid(page, "unit_of_measure");
      const stored = inUse.rows.find((row) => row.entry_id === unit);
      assert(stored.references_known === true, "the units tab does not track references");
      assert(stored.reference_count === 1, `the fresh unit answers ${stored.reference_count} references`);
      const panel = await readCategoriesPanel(page);
      const row = panel.rows.find((item) => item.entry === unit);
      assert(row.refs === "1", `the row carries no reference count: ${JSON.stringify(row.refs)}`);
      // p. 50-51: the abbreviation is the first column, the name the second.
      assert(panel.heads.some((head) => /Unit Abbreviation/i.test(head)), `the first column is ${JSON.stringify(panel.heads)}`);
      assert(panel.heads.some((head) => /Unit Name/i.test(head)), `the second column is ${JSON.stringify(panel.heads)}`);
      // The third claim is the one this walk found broken rather than merely unwalked: the tab
      // switches its "In use" header and cell on tab.hasReferences (workspace-administration.ts:6261,
      // 6289), and it reads that tab off the grid reply in preference to the strip's entry (:6252).
      // The grid reply carried the catalogue copy, which never had the flag - only category_tabs
      // (administration_application.py:945) injected it - so the count lived in the row attribute and
      // the column was absent. The fix names the flag on the grid's own tab; this proves both halves.
      assert(panel.heads.some((head) => /In use/i.test(head)), `no In use column: ${JSON.stringify(panel.heads)}`);
      assert(row.refCell === "1", `the In use cell prints ${JSON.stringify(row.refCell)}`);
      assert(row.cells.length === panel.heads.length,
        `the row prints ${row.cells.length} cells under ${panel.heads.length} headers: ${JSON.stringify({ heads: panel.heads, cells: row.cells })}`);
      // Whatever else the tab holds is recorded rather than asserted: the sealed project ships its
      // own units, and a seeded one may legitimately be in use by a seeded resource.
      const others = panel.rows.filter((item) => item.entry !== unit).map((item) => [item.entry, item.refCell]);
      const mark = netWrites.length;
      await clickCategoryControl(page, `[data-admin-cat-delete="${unit}"]`, "the unit's Delete");
      const asked = await waitConfirm(page, "still in use");
      assert(asked.confirmText.includes("records that use it"), `the prompt hides p. 51's promise: ${asked.confirmText}`);
      assert(wroteTo(mark, `/dictionaries/unit_of_measure/${unit}`).length === 0,
        "the in-use delete reached the server before the operator answered");
      await capture(page, "06-in-use-prompt");
      const tick = await noticeTick(page);
      await clickCategoryControl(page, '[data-admin-cat-confirm="yes"]', "the prompt's Yes button");
      const said = await waitNoticeWritten(page, "ok", "Category value deleted", tick);
      assert(said.includes("detached"), `the detach was not reported to the operator: ${JSON.stringify(said)}`);
      const forced = netWrite(mark, `/dictionaries/unit_of_measure/${unit}`);
      assert(forced.status === 200, `the confirmed delete answered ${forced.status}`);
      const body = parseBody(forced);
      assert(body.confirm_in_use === true, `the Yes answer arrived as ${forced.body}`);
      const after = await rest(page, "GET", RESOURCES_API);
      const kept = after.resources.find((item) => item.resource_id === resourceId);
      assert(kept, "p. 51's resource did not survive the delete");
      assert(!kept.unit_of_measure, `the unit is still on the resource: ${JSON.stringify(kept.unit_of_measure)}`);
      const gone = (await grid(page, "unit_of_measure")).rows.map((item) => item.entry_id);
      assert(!gone.includes(unit), "the deleted unit is still listed");
      // Clean up the resource the walk minted to make p. 51's case real.
      const removed = await rest(page, "DELETE", `${RESOURCES_API}/${resourceId}`, { expected_revision: kept.record_revision });
      assert(removed.status === 200, `the resource cleanup answered ${removed.status} ${removed.code}`);
      const tail = await rest(page, "GET", RESOURCES_API);
      assert(!tail.resources.some((item) => item.resource_id === resourceId), "the resource stayed behind");
      resources.splice(resources.indexOf(resourceId), 1);
      created.splice(created.indexOf(`unit_of_measure/${unit}`), 1);
      await capture(page, "07-detached");
      return {
        inUseColumn: row.refCell, refsAttribute: row.refs, otherRefCells: others.slice(0, 4),
        heads: panel.heads, promptText: asked.confirmText.slice(0, 150),
        wroteBeforeAnswer: false, yesBodyKeys: Object.keys(body).sort(), notice: said,
        resourceKept: true, unitBlanked: !kept.unit_of_measure, resourceGone: true,
      };
    });

    await scenario("06", "p. 50 step 4: the notebook view columns write the row they sit on", async () => {
      await pickCategoryTab(page, "notebook_topic");
      const topic = `${PREFIX}NT`;
      await addValue(page, topic, `Row 95 notebook ${SHORT}`);
      recordMint(created, `notebook_topic/${topic}`);
      const panel = await readCategoriesPanel(page);
      const row = panel.rows.find((item) => item.entry === topic);
      assert(row.boxes.length === 4, `the notebook row carries ${row.boxes.length} view columns`);
      assert(row.boxes.map((box) => box.name).join(",") === "eps,project,wbs,activity",
        `the columns are ${row.boxes.map((box) => box.name).join(",")}`);
      assert(row.boxes.every((box) => !box.checked && !box.disabled), `a fresh topic starts ${JSON.stringify(row.boxes)}`);
      // The value form offers the same four boxes before the value exists, which is how
      // p. 50 step 4 can mark them after Add.
      assert(panel.draftBoxes.map((box) => box.name).join(",") === "eps,project,wbs,activity",
        `the value form offers ${JSON.stringify(panel.draftBoxes.map((box) => box.name))}`);
      const mark = netWrites.length;
      const tick = await noticeTick(page);
      await clickCategoryControl(page, `[data-admin-cat-attr][data-admin-cat-entry="${topic}"][data-attr-name="eps"]`, "the EPS column");
      const said = await waitNoticeWritten(page, "ok", "Notebook columns saved", tick);
      const put = netWrite(mark, `/dictionaries/notebook_topic/${topic}`);
      assert(put.method === "PATCH" || put.method === "PUT", `the checkbox sent ${put.method}`);
      const sent = parseBody(put);
      assert(sent.attributes?.eps === true, `the write carried ${JSON.stringify(sent.attributes)}`);
      assert(typeof sent.expected_revision === "number", `the checkbox arrived without a revision: ${put.body}`);
      assert(sent.label === `Row 95 notebook ${SHORT}`, `the checkbox dropped the label: ${put.body}`);
      // A view column and a label share one entry, so ticking a box costs a revision.
      const after = await rest(page, "GET", `${DICT_API}/notebook_topic/${topic}`);
      assert(after.entry.attributes.eps === true, `the store keeps ${JSON.stringify(after.entry.attributes)}`);
      assert(after.entry.revision === sent.expected_revision + 1, `revision went ${sent.expected_revision} to ${after.entry.revision}`);
      const repainted = (await readCategoriesPanel(page)).rows.find((item) => item.entry === topic);
      assert(repainted.boxes.find((box) => box.name === "eps").checked, "the column did not stay ticked after the reload");
      assert(repainted.boxes.find((box) => box.name === "project").checked === false, "ticking EPS also ticked Project");
      assert(repainted.revision === String(after.entry.revision), `the grid still prints revision ${repainted.revision}`);
      await capture(page, "08-notebook-columns");
      return {
        columns: row.boxes.map((box) => box.name), verb: put.method, notice: said,
        bodyKeys: Object.keys(sent).sort(), revision: after.entry.revision, attributes: after.entry.attributes,
      };
    });

    await scenario("07", "p. 45 WBS Category: renaming the tab is a preferences write, values untouched", async () => {
      await pickCategoryTab(page, "wbs_category");
      const before = await grid(page, "wbs_category");
      const mark = netWrites.length;
      const panel = await readCategoriesPanel(page);
      assert(panel.wbsForm, "the WBS tab shows no rename form");
      assert(panel.wbsValue === WBS_DEFAULT || panel.wbsValue === "WBS Category", `the field starts as ${JSON.stringify(panel.wbsValue)}`);
      const renamed = `Phase ${SHORT}`;
      const tick = await noticeTick(page);
      const typed = await page.evaluate(`(() => {
        const input = document.querySelector('[data-admin-wbs-form] [name="admin-wbs-name"]');
        if (!input || input.disabled) return false;
        input.value = ${JSON.stringify(renamed)};
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new Event("change", { bubbles: true }));
        const submit = document.querySelector('[data-admin-wbs-form] button[type=submit]');
        if (!submit || submit.disabled) return false;
        submit.click();
        return true;
      })()`);
      assert(typed, "the WBS rename form could not be filled or submitted");
      const said = await waitNoticeWritten(page, "ok", "WBS category renamed", tick);
      assert(said.includes("values keep their assignments"), `the served sentence is ${JSON.stringify(said)}`);
      // p. 45: the new name becomes the tab's own label and the values stay put. The label comes from
      // the tabs answer rather than from the grid this write reloads, so the walk waits it in beats
      // instead of reading the strip once.
      let strip = (await readCategoriesPanel(page)).tabs.find((tab) => tab.code === "wbs_category");
      let renameBeats = 0;
      while (strip.text !== renamed && renameBeats < 10) {
        await sleep(500);
        renameBeats += 1;
        strip = (await readCategoriesPanel(page)).tabs.find((tab) => tab.code === "wbs_category");
      }
      assert(strip.text === renamed, `the tab still reads ${JSON.stringify(strip.text)}`);
      const after = await grid(page, "wbs_category");
      assert(after.rows.map((row) => row.entry_id).join(",") === before.rows.map((row) => row.entry_id).join(","),
        "renaming the category moved its values");
      const pref = await rest(page, "GET", `${ADMIN_API}/preferences`);
      assert(pref.preferences?.wbs_category_name === renamed, `the preference reads ${JSON.stringify(pref.preferences)}`);
      const write = netWrite(mark, "/administration/preferences");
      assert(["PUT", "PATCH", "POST"].includes(write.method), `the rename sent ${write.method}`);
      assert(parseBody(write).wbs_category_name === renamed, write.body);
      // Put the default back: this row leaves no renamed category behind.
      const backTick = await noticeTick(page);
      const restored = await page.evaluate(`(() => {
        const input = document.querySelector('[data-admin-wbs-form] [name="admin-wbs-name"]');
        if (!input) return false;
        input.value = ${JSON.stringify(WBS_DEFAULT)};
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new Event("change", { bubbles: true }));
        document.querySelector('[data-admin-wbs-form] button[type=submit]')?.click();
        return true;
      })()`);
      assert(restored, "the rename form vanished before the walk could restore the default");
      await waitNoticeWritten(page, "ok", "WBS category renamed", backTick);
      let back = (await readCategoriesPanel(page)).tabs.find((tab) => tab.code === "wbs_category");
      let restoreBeats = 0;
      while (back.text !== WBS_DEFAULT && restoreBeats < 10) {
        await sleep(500);
        restoreBeats += 1;
        back = (await readCategoriesPanel(page)).tabs.find((tab) => tab.code === "wbs_category");
      }
      assert(back.text === WBS_DEFAULT, `the tab was left reading ${JSON.stringify(back.text)}`);
      await capture(page, "09-wbs-renamed");
      return {
        from: panel.wbsValue, to: renamed, tabLabel: strip.text, notice: said, verb: write.method,
        valuesUntouched: true, restoredTo: back.text, preferenceRevision: pref.preferences.revision,
        renameBeats, restoreBeats, bodyBytes: (write.bodyFull ?? "").length,
      };
    });

    await scenario("08", "pp. 45-50 rename: the id is locked, and a stale revision loses the write", async () => {
      await pickCategoryTab(page, "document_type");
      const entryId = `${PREFIX}DT`;
      await addValue(page, entryId, `Row 95 document ${SHORT}`);
      recordMint(created, `document_type/${entryId}`);
      const mark = netWrites.length;
      // Help renames by double-clicking the row; the served dialog offers a button and
      // locks the identity field, which is what makes p. 45's identity claim real.
      await clickCategoryControl(page, `[data-admin-cat-edit="${entryId}"]`, "the Rename button");
      const editing = await readCategoriesPanel(page);
      assert(editing.formOpen, "Rename did not open the value form");
      assert(editing.entryIdReadonly === true, "the value field is editable during a rename");
      assert(editing.entryIdValue === entryId, `the form is seeded with ${JSON.stringify(editing.entryIdValue)}`);
      assert(editing.mode === "Save value", `the submit reads ${JSON.stringify(editing.mode)}`);
      assert(editing.draftBoxes.length === 0, "a document type offers notebook columns");
      const newName = `Row 95 renamed ${SHORT}`;
      await setCategoryField(page, "admin-cat-label", newName);
      const tick = await noticeTick(page);
      await pressCategorySubmit(page);
      await waitNoticeWritten(page, "ok", "Category value saved", tick);
      const put = netWrite(mark, `/dictionaries/document_type/${entryId}`);
      assert(put.method === "PATCH" || put.method === "PUT", `the rename sent ${put.method}`);
      const sent = parseBody(put);
      assert(sent.entry_id === undefined, `the rename carried an id in the body: ${put.body}`);
      assert(typeof sent.expected_revision === "number", `the rename arrived without a revision: ${put.body}`);
      assert(sent.parent_entry_id === null && "attributes" in sent,
        `the rename did not resend the whole row: ${put.body}`);
      const stored = await rest(page, "GET", `${DICT_API}/document_type/${entryId}`);
      assert(stored.entry.label === newName && stored.entry.entry_id === entryId, JSON.stringify(stored.entry));
      // Now a second writer spends the revision the open form is still holding.
      await clickCategoryControl(page, `[data-admin-cat-edit="${entryId}"]`, "the Rename button again");
      const raced = await rest(page, "PATCH", `${DICT_API}/document_type/${entryId}`, {
        label: `Row 95 elsewhere ${SHORT}`, sequence: stored.entry.sequence, is_active: true,
        attributes: stored.entry.attributes ?? {}, expected_revision: stored.entry.revision,
      });
      assert(raced.status === 200, `the other writer answered ${raced.status} ${raced.code}`);
      await setCategoryField(page, "admin-cat-label", `Row 95 lost ${SHORT}`);
      const conflictTick = await noticeTick(page);
      await pressCategorySubmit(page);
      const refused = await waitNoticeWritten(page, "error", "ADMIN_DICTIONARY_REVISION_CONFLICT", conflictTick);
      assert(refused.includes("The value was not saved"), `the refusal sentence is ${JSON.stringify(refused)}`);
      const conflict = wroteTo(mark, `/dictionaries/document_type/${entryId}`).filter((entry) => entry.status === 409);
      assert(conflict.length === 1, `the refused rename produced ${conflict.length} conflict answers`);
      // The panel drops the edit mode and reloads, so the operator sees the other text.
      const back = await readCategoriesPanel(page);
      assert(back.mode === "Add value", `the form stayed in edit mode: ${JSON.stringify(back.mode)}`);
      const survivor = await rest(page, "GET", `${DICT_API}/document_type/${entryId}`);
      assert(survivor.entry.label === `Row 95 elsewhere ${SHORT}`, `the refused writer's text won: ${survivor.entry.label}`);
      const clean = await rest(page, "DELETE", `${DICT_API}/document_type/${entryId}`, {
        expected_revision: survivor.entry.revision,
      });
      assert(clean.status === 200, `the cleanup delete answered ${clean.status} ${clean.code}`);
      created.splice(created.indexOf(`document_type/${entryId}`), 1);
      await capture(page, "10-rename-and-conflict");
      return {
        renameGesture: "button", identityReadonly: true, verb: put.method, bodyKeys: Object.keys(sent).sort(),
        staleRevision: sent.expected_revision, spentBy: raced.entry?.revision ?? survivor.entry.revision,
        refusedWith: 409, notice: refused, survivorLabel: survivor.entry.label,
      };
    });

    await scenario("09", "the search box, the single-click deletes Help never mentions, and a clean tab", async () => {
      await pickCategoryTab(page, "issue_type");
      const base = (await readCategoriesPanel(page)).rows.map((row) => row.entry);
      const keep = `${PREFIX}I1`;
      const plain = `${PREFIX}I2`;
      await addValue(page, keep, `Row 95 searchable ${SHORT}`);
      await addValue(page, plain, `Row 95 ordinary ${SHORT}`);
      mintedLedger.push(`issue_type/${keep}`, `issue_type/${plain}`);
      const mark = netReads.length;
      const shown = (await readCategoriesPanel(page)).rows.map((row) => row.entry);
      assert(shown.length === base.length + 2, `the tab went from ${base.length} values to ${shown.length}: ${shown.join(",")}`);
      const searchMark = await searchGrid(page, "searchable");
      const filtered = (await readCategoriesPanel(page)).rows.map((row) => row.entry);
      assert(filtered.join(",") === keep, `the filter left ${filtered.join(",")}`);
      const asked = gridsSince(mark).filter((entry) => entry.query.includes("search="));
      assert(asked.length > 0, `the search field made no filtered request: ${JSON.stringify(gridsSince(mark).map((entry) => entry.query))}`);
      assert(asked[asked.length - 1].query.includes("search=searchable"), asked[asked.length - 1].query);
      const panel = await readCategoriesPanel(page);
      assert(panel.count.startsWith("1 "), `the count strip reads ${JSON.stringify(panel.count)}`);
      const none = await searchGrid(page, `nothing-${SHORT}`);
      const empty = await readCategoriesPanel(page);
      assert(empty.rows.length === 0, `a search that matches nothing left ${empty.rows.length} rows`);
      // The filter has one notice, not two: the tab renders the same
      // "This category has no values yet." sentence whether the category is empty or the search
      // matched nothing (workspace-administration.ts:6294), so an over-strict filter is silent in
      // exactly the way p. 44's Tip would warn about.
      assert(/no values yet/i.test(empty.empty), `a search that matches nothing reads ${JSON.stringify(empty.empty)}`);
      assert(gridsSince(none).length > 0, "the second search made no request");
      await searchGrid(page, "");
      const back = await readCategoriesPanel(page);
      assert(back.rows.length === base.length + 2, `clearing the filter returned ${back.rows.length} of ${base.length + 2} rows`);
      // Help pp. 44-51 close every delete with "Click Yes". Two values that nothing
      // references go with one click and no prompt of any kind.
      const writeMark = netWrites.length;
      const dialogsBefore = dialogs.length;
      const firstTick = await noticeTick(page);
      await clickCategoryControl(page, `[data-admin-cat-delete="${keep}"]`, "the first Delete");
      await waitNoticeWritten(page, "ok", "Category value deleted", firstTick);
      const afterFirst = await readCategoriesPanel(page);
      assert(!afterFirst.confirmText, "an unreferenced value grew a confirmation prompt");
      assert(afterFirst.rows.length === 1, `the tab now holds ${afterFirst.rows.length} rows`);
      const second = wroteTo(writeMark, `/dictionaries/issue_type/${keep}`).slice(-1)[0];
      assert(second.method === "DELETE", `the click sent ${second.method}`);
      const flags = parseBody(second);
      assert(flags.cascade_children === false && flags.confirm_in_use === false,
        `a plain delete carried ${JSON.stringify(flags)}`);
      const lastTick = await noticeTick(page);
      await clickCategoryControl(page, `[data-admin-cat-delete="${plain}"]`, "the second Delete");
      await waitNoticeWritten(page, "ok", "Category value deleted", lastTick);
      assert(dialogs.length === dialogsBefore, `a native dialog interrupted the deletes: ${JSON.stringify(dialogs.slice(dialogsBefore))}`);
      // Everything the earlier scenarios stored is removed the same way, then read
      // back tab by tab so the dialog is left exactly as the opening found it.
      const removedNow = [];
      for (const item of [...created]) {
        const [code, entryId] = item.split("/");
        const view = await rest(page, "GET", `${DICT_API}/${code}/${entryId}`);
        assert(view.status === 200, `${item} was already gone (${view.status})`);
        const gone = await rest(page, "DELETE", `${DICT_API}/${code}/${entryId}`, {
          expected_revision: view.entry.revision,
        });
        assert(gone.status === 200, `the cleanup of ${item} answered ${gone.status} ${gone.code}`);
        removedNow.push(item);
        created.splice(created.indexOf(item), 1);
      }
      const debris = [];
      for (const code of ["baseline_type", "risk_category", "notebook_topic", "unit_of_measure", "document_type", "issue_type"]) {
        const rows = (await grid(page, code)).rows.map((row) => row.entry_id);
        if (rows.some((entryId) => entryId.startsWith(PREFIX))) debris.push(`${code}: ${rows.filter((entryId) => entryId.startsWith(PREFIX)).join(",")}`);
      }
      assert(debris.length === 0, `values this walk left behind: ${debris.join(" | ")}`);
      const asPainted = (await readCategoriesPanel(page)).rows.map((row) => row.entry);
      assert(asPainted.every((entryId) => !entryId.startsWith(PREFIX)),
        `the painted tab still shows ${asPainted.join(",")}`);
      const trail = await rest(page, "GET", `${ADMIN_API}/history`);
      assert(trail.status === 200, `the trail read answered ${trail.status} ${trail.code}`);
      const mine = (trail.events ?? []).filter((event) => String(event.entity_id).includes(PREFIX));
      assert(mine.length > 0, "the trail holds nothing this walk wrote");
      assert(mine.every((event) => event.actor_id === "preview-admin"),
        `someone else is in the trail: ${JSON.stringify(mine.slice(0, 2))}`);
      assert(resources.length === 0, `a resource was left behind: ${resources.join(",")}`);
      await capture(page, "11-cleanup");
      return {
        filteredTo: filtered, searchQuery: asked[asked.length - 1].query, emptyNotice: empty.empty,
        plainDeleteBodyKeys: Object.keys(flags).sort(), promptForPlainDelete: false,
        nativeDialogs: dialogs.length, valuesRemoved: removedNow.length, trailEvents: mine.length,
        trailActions: [...new Set(mine.map((event) => event.action))].sort(),
      };
    });

    assert(created.length === 0, `values left in the register: ${created.join(",")}`);
    assert(resources.length === 0, `resources left in the register: ${resources.join(",")}`);
    report.mintedDuringRun = [...mintedLedger];
    report.noiseAttribution = {
      apiFailures: attributeWitnessNoise(report, "apiFailures", [
        {
          scenario: "08", urlPath: `${DICT_API}/document_type/${PREFIX}DT`, status: 409, count: 1,
          reason: "the harness wrote the same row while the rename form was open, so the form lost its revision",
        },
      ]),
      exceptions: attributeWitnessNoise(report, "exceptions", []),
      consoleErrors: attributeWitnessNoise(report, "consoleErrors", []),
    };
    const unexplained = [report.apiFailures, report.exceptions, report.consoleErrors]
      .reduce((total, list) => total + (Array.isArray(list) ? list.length : 0), 0);
    assert(unexplained === 0, `unexplained noise: ${JSON.stringify({ apiFailures: report.apiFailures, exceptions: report.exceptions, consoleErrors: report.consoleErrors })}`);
    assert(dialogs.length === 0, `the dialog raised ${dialogs.length} native modal(s): ${JSON.stringify(dialogs)}`);
  } catch (error) {
    if (report) report.fatal = String(error && error.stack ? error.stack : error);
    record(current, "the walk stopped", "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  } finally {
    if (witness) await witness.stop();
    if (report) {
      // Published where the capture is actually finished. Every verb, idempotency-key and ordering
      // claim this row makes is read off these rows, so a reviewer has to be able to put a claim
      // against the request that earned it; whole bodies stay internal and the artifact carries only
      // their length, and reads are kept to the two routes the walk reasons about plus a total.
      report.wireWrites = netWrites.map((entry) => ({
        scenario: entry.scenario, method: entry.method, path: entry.path, status: entry.status,
        seq: entry.seq, idempotencyKey: entry.idempotencyKey, bodyBytes: (entry.bodyFull ?? "").length,
      }));
      report.wireReads = netReads
        .filter((entry) => entry.path.startsWith(GRID_API) || entry.path.startsWith(DICT_API))
        .map((entry) => ({ scenario: entry.scenario, path: entry.path, status: entry.status, seq: entry.seq }));
      report.wireReadsTotal = netReads.length;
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
