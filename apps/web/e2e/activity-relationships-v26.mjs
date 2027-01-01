#!/usr/bin/env node
/**
 * Version 26 relationship acceptance (ACT-012).
 *
 * Proves in the real preview that relationships can be drawn on the Gantt
 * chart from bar edge to bar edge, exactly as the V26 Help documents
 * (finish→start FS, finish→finish FF, start→finish SF, start→start SS), that
 * the drag shows a hint naming the type that will be created, that the new
 * relationship is persisted by the authenticated relationship API and comes
 * back with its arrow after a full reload, that the arrow context menu edits
 * type and lag with optimistic revision and deletes only after confirmation,
 * that drawing is unavailable while relationship lines are hidden, and that
 * the gesture keeps its geometry in en LTR and fa RTL at 1280/1366/1920.
 *
 * Scenarios 12 and 13 witness the other half of the arrow story: the command that removes a row and
 * rejoins its neighbours. TB-FUNC-02 booked Edit > Dissolve as PARTIAL for two reasons — the shell
 * always posted `retain_lag=false` because the shipped User Preferences dialog carried no Calculations
 * tab to set it from, and no leg had ever pressed the command in a served browser, only read its
 * refusal sentence. The second reason was first written as "the witness dataset holds no row with both
 * halves", which the fixture contradicts: A155 takes A145→A155 in (src/construction_pm/preview/fixtures.py:285)
 * and A155→A180 out (:296). The missing thing was the press, so the rows below are chosen from what the
 * dataset and this walk's own drags actually build. Scenario 12 presses the Edit toolbar's icon on that
 * seeded row with Retain lag marked, after giving its two arrows 1d and 2d, and witnesses the summed
 * rejoin (pages.txt:29500-29503). Scenario 13 presses it on A190 - one predecessor and one successor as
 * seeded (:297, :298), two of each after scenarios 10 and 11 draw A150→A190 and A190→A210 - with the box
 * cleared, where all four rejoins must land at zero (pages.txt:11328-11331). A200, the other seeded
 * both-halves row, is deliberately not used: dissolving it would rejoin A190→A210, which scenario 11 has
 * already drawn, and the dissolve service creates its rejoins through the same relationship API that
 * refuses a duplicate pair (src/construction_pm/activity_dissolve_api.py:106). Both legs read the same
 * toolbar icon first - refused with the missing half named on A170 (no successor) and on the chain's head
 * A100 (no predecessor), live on the qualifying row - and the POST document is taken out of the network,
 * so the field the server reads is witnessed rather than inferred.
 *
 * Reading that icon is what found a product defect rather than a test gap. Selecting a row does not
 * re-render the workspace: `workspace-view.ts::applyIncrementalWorkspaceUpdate` patches the rows, the
 * Gantt bars, the Add menu and the details pane and returns, and the tool rails were not in that list.
 * Every icon whose refusal depends on the selection therefore kept the disabled markup of the paint
 * before the click, so on a row the grid had already selected the Edit toolbar still printed "select an
 * activity in the grid first" and refused to press - for Dissolve, Link, Unlink, Edit Activity,
 * Predecessors, Successors, Trace Logic and Assign Resources alike. The rails are now repainted from the
 * same session a full render builds (apps/web/src/workspace-view.ts::buildToolbarSession,
 * apps/web/src/workspace-toolbar-view.ts::refreshToolbarRailCommands), scenario 12 asserts the state of
 * two different icons on the selected row, and
 * `src/workspace-toolbar-rail-refresh.test.ts` holds the route and the repaint with planted mutants.
 *
 * The same legs then found the defect one layer down, where the rail was telling the truth. Every
 * activity write reloads the project through `main.ts::refreshWorkspaceAfterWbsMutation`, and that
 * reload carried the window, the group/sort/filter and the selected WBS node across the re-read while
 * dropping the selected activity - so a row the operator had selected un-selected itself a beat after
 * the write landed, and the eight commands above refused it with the same sentence, correctly, because
 * the state had lost the selection. Scenario 13's lag writes are exactly such a write, which is why the
 * leg now names the selected row before it presses; `main.ts::carryActivitySelection` keeps the
 * selection while the re-read still holds its rows.
 *
 * Scenario 13 still failed after that repair, and the reason was a third layer with the same shape one
 * step further out. The preferences dialog closes by writing the layout, and `main.ts::commitLayout`
 * painted its success from `next` - the state read *before* the save was awaited, a round trip that
 * measured 1.4 s on the served preview. A row clicked while that POST was in flight was therefore
 * painted back to unselected by the write that had nothing to do with selection. The deselect is
 * invisible to a MutationObserver watching the rows because the paint replaces an ancestor: with the
 * paint primitives instrumented, the frame that carried the selected row was `innerHTML` on
 * `div.workspace` from `renderMainWorkspace` ← `renderApp` ← `commitLayout` ← `publishPreference`.
 * That paint now carries the live selection through the same helper, so only the layout travels.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/activity-relationships-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it in the teardown, because the CI witness job builds and
 *   serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a preview you already serve;
 *   then nothing is booted and nothing is stopped.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-13";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const suiteName = "activity-relationships-v26";
const outDir = join(artifactsDir, suiteName);
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `${suiteName}-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const projectId = "preview-rps-01";
/* The Edit > User Preferences dialog and the single Calculations box scenarios 12 and 13 drive. These are
 * the renderer's own names, and `workspace-preference-live-wiring.test.ts` follows the same field name from
 * this markup through the register to the request the dissolve press builds; the walk below is the browser
 * half of that route. */
const PREF_DIALOG = 'dialog[data-desktop-dialog="user-preferences"]';
const PREF_FORM = `${PREF_DIALOG} form[data-dialog-form="user-preferences"]`;
/** The register the OK press writes, keyed per account (workspace-user-preferences.ts:74). */
const PREF_STORAGE_PREFIX = "cubi:workspace-user-preferences:v1";
const DISSOLVE_BUTTON = '[data-tool-rail-button][data-tool-command-id="edit.dissolve"]';
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scheduleWrites = [];
const relationshipWrites = [];
// Scenarios 12 and 13 press Edit > Dissolve, whose body is the half the server reads (`retain_lag`)
// and which the two arrays above record only as a method and a URL. Capture the document itself so the
// artifact can say what the shipped client posted rather than what its tests claim it would post.
const dissolveWrites = [];
/* A write that comes back 409 is a different fact from a write that was never sent, and a 200 whose body says
 * the row is still there is a different fact from either. The arrays above record the request; this map lets
 * the response listeners stamp what the server actually answered onto the record the scenarios assert on, so
 * an artifact can tell "the client never asked" from "the server refused" from "the server said yes and the
 * screen kept drawing". */
const writesByRequestId = new Map();
const scenarios = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

// A scenario's id is the register's address for it: `scenario-register-row-sync.mjs` writes the list into the row's
// note (`ids 01,02,…`) and refuses an artifact whose ids are not unique, because a row whose ids move between runs
// cannot be re-scored against anything. Spreading a body's details *after* these four fields broke both halves of
// that contract silently: 8 of this harness's 11 bodies returned the relationship they had just drawn, so scenario
// `02` was published as `REL-MY1AZOA8-W5B2OT`, and scenario `07` - which edits that same relationship - published
// the identical id a second time. Measured on github-actions run 51546048968 (11 scenarios, 11 pass, 0 fail), where
// the sync answered `duplicate scenario ids in the artifact` and would not book the row at all. The keys are now
// `relationshipId`, and a shadowing key fails loudly at the point it is written: a red leg that names the scenario
// is worth more than a green leg whose ids are different on every run.
const RESERVED_SCENARIO_KEYS = ["id", "name", "status", "at"];

function record(id, name, status, details = {}) {
  const shadow = RESERVED_SCENARIO_KEYS.filter((key) => key in details);
  if (shadow.length) {
    throw new Error(`REPORT_SHAPE: scenario ${id} returns reserved key(s) ${shadow.join(", ")} - name the detail (e.g. relationshipId) so the register's ids stay the scenarios' own`);
  }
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
    throw error;
  }
}

async function capture(page, name) {
  const file = `${suiteName}/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setViewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await sleep(400);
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

async function clickVisible(page, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const element = [...document.querySelectorAll(${JSON.stringify(selector)})]
      .find((item) => item.getClientRects().length > 0 && !item.disabled);
    if (!element) return false;
    element.click();
    return true;
  })()`);
  assert(clicked, `${label} is missing`);
  await sleep(350);
}

async function waitForLinks(page, expected, label) {
  const deadline = Date.now() + 15000;
  let latest = null;
  while (Date.now() < deadline) {
    latest = await linksState(page);
    if (latest.count === expected) return latest;
    await sleep(150);
  }
  throw new Error(`${label}: ${latest?.count} links, expected ${expected}: ${JSON.stringify(latest?.links)}`);
}

async function linksState(page) {
  return page.evaluate(`(() => ({
    count: document.querySelectorAll("#cp-gantt [data-gantt-link]").length,
    hiddenLayer: !document.querySelector("#cp-gantt .cp-gantt-links"),
    edgeHandles: document.querySelectorAll("#cp-gantt [data-gantt-link-edge]").length,
    primaryBars: document.querySelectorAll("#cp-gantt [data-gantt-bar-primary='true']").length,
    dragActive: document.querySelectorAll("[data-gantt-link-dragging]").length,
    links: [...document.querySelectorAll("#cp-gantt [data-gantt-link]")].map((path) => ({
      id: path.getAttribute("data-gantt-link"),
      type: path.getAttribute("data-link-type"),
      from: path.getAttribute("data-link-from"),
      to: path.getAttribute("data-link-to"),
      critical: path.classList.contains("is-critical"),
    })),
    lagBadges: [...document.querySelectorAll("#cp-gantt [data-gantt-lag-for]")].map((badge) => ({
      relationshipId: badge.getAttribute("data-gantt-lag-for"),
      text: (badge.textContent || "").trim(),
    })),
    dir: document.documentElement.dir || "ltr",
    overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
  }))()`);
}

async function barRects(page, ids) {
  return page.evaluate(`(() => {
    const result = {};
    for (const id of ${JSON.stringify(ids)}) {
      const row = document.querySelector('#cp-gantt [data-gantt-activity-id="' + id + '"]');
      const bar = row?.querySelector(".cp-gantt-bar[data-gantt-bar-primary='true']");
      if (!bar) { result[id] = null; continue; }
      const rect = bar.getBoundingClientRect();
      result[id] = { left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, height: rect.height };
    }
    return result;
  })()`);
}

/*
 * Where a drag handle actually is, and whether it owns that pixel.
 *
 * The strip a user aims at is `[data-gantt-link-edge]`: `apps/web/public/styles.css:6480` gives it
 * `width: 7px; z-index: 4; cursor: crosshair` and hangs it 4 px outside the bar's edge. Pressing the bar's
 * edge instead is a guess about where that strip landed, and the guess is not always the strip. Measured
 * 2026-12-31 at 1366x768 with the locale pinned to en: the top element at the centre of A100's finish
 * handle was `path.cp-gantt-link-hit` - the 8 px `pointer-events: stroke` hit path (`styles.css:6508`) of
 * A100's own outgoing FS arrow, whose path starts at `data-link-from-x="0"` because A100's finish is the
 * content's left edge - and the handle was not in `elementsFromPoint` at all. The reason is in the sheet:
 * `.cp-gantt-row` is `position: relative; z-index: 1` (`styles.css:6424`), which makes each row a stacking
 * context, so the handle's `z-index: 4` is resolved inside the row and can never rise above the sibling
 * `svg.cp-gantt-links` at `z-index: 2` (`:6503`). Where an arrow's stroke crosses a bar's edge, the arrow
 * takes the press the handle exists to receive; where it misses by a pixel the handle wins - A110, A120,
 * A130, A140, A145, A150, A160 measured the handle on top, and A110, A120, A140, A160 lost their *start*
 * handles the same way to an incoming arrow. Because the lane an arrow leaves on is computed from the
 * seeded dates, which of a bar's edges are stolen moves with the calendar.
 *
 * So the harness presses inside the handle's own strip and refuses one it cannot reach at all. Which
 * column to press is measured, not assumed: the scan walks the handle's own 7 px from its centre outward
 * (then one pixel inside its top and bottom edges) and takes the first point that resolves back to that
 * handle. A relationship drawn by an earlier scenario moves an arrow's hit stroke across neighbours -
 * scenario 04's A145 start was owned with 15 arrows stored and covered once scenarios 02 and 03 had added
 * two more - so the free column is a property of the painted network at press time, exactly as it is for a
 * user nudging the pointer. A handle whose every column is covered is still refused, and the refusal names
 * the element on top: a product fact the operator can act on, where pressing blind reported "the drag did
 * not start on the bar edge" about a strip the browser never received.
 */
async function handleCentre(page, id, edge) {
  return page.evaluate(`(() => {
    const row = document.querySelector('#cp-gantt [data-gantt-activity-id="' + ${JSON.stringify(id)} + '"]');
    const handle = row?.querySelector('[data-gantt-link-edge=' + ${JSON.stringify(edge)} + ']');
    if (!handle) return null;
    const r = handle.getBoundingClientRect();
    const round = (n) => Math.round(n * 10) / 10;
    const centreX = round((r.left + r.right) / 2);
    const centreY = round((r.top + r.bottom) / 2);
    const owns = (x, y) => document.elementFromPoint(x, y)?.closest?.("[data-gantt-link-edge]") === handle;
    const seen = new Set();
    for (const y of [centreY, round(r.top + 1), round(r.bottom - 1)]) {
      for (let offset = 0; offset <= 3.5; offset += 0.5) {
        for (const raw of [centreX + offset, centreX - offset]) {
          const x = round(raw);
          if (x < round(r.left) || x > round(r.right) || seen.has(x + "@" + y)) continue;
          seen.add(x + "@" + y);
          if (owns(x, y)) return { x, y, owns: true, left: round(r.left), right: round(r.right), columnsTried: seen.size, topElement: null, topEdge: null, topOwner: null };
        }
      }
    }
    const top = document.elementFromPoint(centreX, centreY);
    return {
      x: centreX,
      y: centreY,
      owns: false,
      left: round(r.left),
      right: round(r.right),
      columnsTried: seen.size,
      topElement: top ? top.tagName + "." + (top.getAttribute("class") || "").slice(0, 44) : null,
      topEdge: top?.closest?.("[data-gantt-link-edge]")?.getAttribute("data-gantt-link-edge") ?? null,
      topOwner: top?.closest?.("[data-gantt-activity-id]")?.getAttribute("data-gantt-activity-id") ?? null,
    };
  })()`);
}

async function dragState(page) {
  return page.evaluate(`(() => {
    const overlay = document.querySelector("#cp-gantt svg.cp-gantt-link-preview-layer");
    const hint = document.querySelector("[data-gantt-link-hint]");
    const body = document.querySelector("#cp-gantt [data-gantt-body]");
    const bodyRect = body?.getBoundingClientRect();
    const path = document.querySelector(".cp-gantt-link-preview");
    const start = (path?.getAttribute("d") ?? "").match(/^M\\s+([\\d.]+)\\s+([\\d.]+)/);
    return {
      active: document.querySelectorAll("[data-gantt-link-dragging]").length > 0,
      previewType: overlay?.getAttribute("data-gantt-link-preview") ?? null,
      path: path?.getAttribute("d") ?? null,
      startXPercent: start ? Number(start[1]) / 10 : null,
      startY: start ? Number(start[2]) : null,
      hintVisible: Boolean(hint && !hint.hidden),
      hintText: (hint?.textContent || "").trim(),
      hintType: hint?.getAttribute("data-gantt-link-type") ?? null,
      targetRow: document.querySelector("#cp-gantt .cp-gantt-row.is-link-target")?.getAttribute("data-gantt-activity-id") ?? null,
      bodyHeight: bodyRect?.height ?? null,
      bodyWidth: bodyRect?.width ?? null,
    };
  })()`);
}

/**
 * Scrolls the Gantt chart so every named row's full height sits inside the visible band.
 *
 * `.cp-gantt-chart` carries `overflow: auto` (`apps/web/public/styles.css:6339`) and is the scroller the
 * bars live in; at 1366x768 the band is 309 px tall over 464 px of content, so `scrollHeight -
 * clientHeight = 155` and rows below it - measured: A150, A155, A180, A170, A190, A200 at their unscrolled
 * midlines 518..682 - cannot receive a press. The band is computed from the element rather than assumed
 * because the row height, the panel and the viewport all move between scenarios.
 *
 * `scrollIntoView({ block: "center" })` is what this harness used to ask for, and a run that aborted in
 * scenario 02 showed why asking is not enough: with the source already inside the band the call was made
 * only for the off-band target, and the press was then measured with `scrollTop` still 0 - the target at
 * y=621.4 in a pane ending at 537.3, blamed on the gesture as "the drag did not start on the bar edge".
 * So the scroll is computed and assigned here, measured against where the scroller already is: a row stays
 * visible at offset `T` when `T` is at least `row.bottom - pane.bottom + now` and at most
 * `row.top - pane.top + now`, with `now` the `scrollTop` being replaced, and the midpoint of that range is
 * written directly to the scroller. The `now` term is not decoration. A rehearsal that lacked it logged
 * `scrollTop 127 -> 25` and read like the app yanking the pane back; `scrollTrail` below settled it frame by
 * frame - at 127 both rows were already inside the band, the bounds were still being computed from a zero
 * origin, so the harness wrote 25 and pushed the rows out itself while no `scroll` event fired at all. Neither
 * the table/chart mirror (`workspace-view.ts:1675-1691`) nor the repaint that re-applies a captured offset
 * (`:7304-7320`) had anything to do with it, which is why this helper no longer claims they did.
 *
 * What the re-ask loop still guards is the one part of that old lesson that measured true: an assignment only
 * becomes evidence once a later turn agrees with it, because a repaint can land in the turns between two CDP
 * round trips. So the offset is re-asked until what the next turn *finds* equals what the previous turn *asked
 * for*, and the caller is told whether the band held (`stable`) or the page kept answering something else.
 */
async function placeRowsInBand(page, ids, { attempts = 5 } = {}) {
  let last = null;
  let asked = null;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    last = await page.evaluate(`(() => {
      const chart = document.querySelector("#cp-gantt .cp-gantt-chart");
      if (!chart) return { ok: false, impossible: true, reason: "no #cp-gantt .cp-gantt-chart in the document", before: null, after: null, wanted: null, max: null, pane: null };
      const c = chart.getBoundingClientRect();
      const max = chart.scrollHeight - chart.clientHeight;
      /* Every row rect below is a position inside the pane as it is ALREADY scrolled, while scrollTop is an
       * absolute offset, so the two bounds are only comparable once the offset being replaced is added back.
       * Dropping that term is what made a pane sitting at 127 be told to go to 25. */
      const now = chart.scrollTop;
      const margin = 6;
      let lo = 0;
      let hi = max;
      const missing = [];
      for (const id of ${JSON.stringify(ids)}) {
        const row = document.querySelector('#cp-gantt [data-gantt-activity-id="' + id + '"]');
        if (!row) { missing.push(id); continue; }
        const r = row.getBoundingClientRect();
        lo = Math.max(lo, r.bottom - c.bottom + margin + now);
        hi = Math.min(hi, r.top - c.top - margin + now);
      }
      const before = Math.round(now * 10) / 10;
      const impossible = missing.length > 0 || lo > hi;
      const wanted = Math.max(0, Math.min(max, Math.round((lo + hi) / 2)));
      chart.scrollTop = wanted;
      const outside = [];
      for (const id of ${JSON.stringify(ids)}) {
        const row = document.querySelector('#cp-gantt [data-gantt-activity-id="' + id + '"]');
        if (!row) { outside.push(id + " (no row)"); continue; }
        const r = row.getBoundingClientRect();
        if (r.top < c.top + 1 || r.bottom > c.bottom - 1) outside.push(id + " at " + (Math.round(((r.top + r.bottom) / 2) * 10) / 10));
      }
      return {
        ok: !impossible && outside.length === 0,
        impossible,
        reason: missing.length ? "no row for " + missing.join(",") : lo > hi ? "rows need scrollTop in [" + Math.round(lo) + "," + Math.round(hi) + "], an empty range" : outside.length ? "still outside after scrolling: " + outside.join(" ") : null,
        before,
        after: Math.round(chart.scrollTop * 10) / 10,
        wanted,
        lo: Math.round(lo),
        hi: Math.round(hi),
        max: Math.round(max * 10) / 10,
        pane: { top: Math.round(c.top * 10) / 10, bottom: Math.round(c.bottom * 10) / 10 },
      };
    })()`);
    if (last.impossible) return { ...last, stable: false, tries: attempt + 1 };
    // `after` cannot prove anything on its own: reading scrollTop back inside the same task returns what was
    // just written. What matters is what survives an await, because the app's scroll sync and its repaint
    // both run in the turns between two CDP round trips. So the offset the previous turn asked for is
    // compared with the offset this turn found, and the offset is re-asked until the two agree.
    if (asked !== null && Math.abs(last.before - asked) <= 1) return { ...last, stable: true, tries: attempt + 1 };
    asked = last.wanted;
    await sleep(150);
  }
  return { ...last, stable: false, tries: attempts, reason: last.ok ? `the band would not hold the requested offset (asked ${asked}, found ${last?.before} after ${attempts} attempts)` : last.reason };
}

/**
 * Names whatever owns the Gantt's vertical offset, measured rather than assumed.
 *
 * A placement that comes back `ok: false` or `stable: false` says the harness asked for an offset and the
 * page answered with a different one; it cannot say who answered. Three candidates exist in the product and
 * they are indistinguishable from a single read: the capture-phase mirror that treats the table and the chart
 * as one surface and re-derives the other pane (`workspace-view.ts:1675-1691`), the repaint that re-applies
 * the offset captured before it (`:7304-7320`), and a simple clamp because the pane cannot scroll that far.
 * So this writes the wanted offset and samples the page at the write, after a frame, and after 60/200/500 ms
 * - the turns a CDP round trip spans - recording both panes' offsets, their client/scroll heights, the row
 * midlines, and every `scroll` event the document sees with the element that fired it. It then tries the
 * mirror's own input (the table) and a third write, because which of the three survives is the answer the fix
 * has to be built on: a value that holds after a re-write is a clamp, one that holds only through the table is
 * the mirror deriving the chart from a table it cannot scroll as far, and one that never holds is a repaint.
 */
async function scrollTrail(page, ids, wanted) {
  return page.evaluate(`(async () => {
    const chart = document.querySelector("#cp-gantt .cp-gantt-chart");
    const table = document.querySelector("#cp-activity-grid .cp-table-wrap");
    const round = (n) => Math.round(n * 10) / 10;
    const mid = (id) => {
      const el = document.querySelector('#cp-gantt [data-gantt-activity-id="' + id + '"]');
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return round((r.top + r.bottom) / 2);
    };
    const snap = (tag) => ({
      tag,
      chart: chart ? round(chart.scrollTop) : null,
      table: table ? round(table.scrollTop) : null,
      mid: ${JSON.stringify(ids)}.map((id) => id + "=" + mid(id)),
    });
    const events = [];
    const note = (event) => {
      const el = event.target;
      if (!el || el === document) return;
      events.push((el.id || el.className || el.tagName).toString().slice(0, 26) + "@" + Math.round(el.scrollTop));
    };
    document.addEventListener("scroll", note, true);
    const frames = [snap("before")];
    const settle = async (tag, waits) => {
      for (const wait of waits) {
        await new Promise((resolve) => setTimeout(resolve, wait));
        frames.push(snap(tag + wait));
      }
    };
    const axis = document.querySelector("#cp-gantt .cp-gantt-axis")?.getBoundingClientRect().height ?? 0;
    const thead = document.querySelector("#cp-activity-grid thead")?.getBoundingClientRect().height ?? 0;
    if (chart) chart.scrollTop = ${wanted};
    frames.push(snap("chart-write"));
    await new Promise((resolve) => requestAnimationFrame(() => resolve()));
    frames.push(snap("chart-rAF"));
    await settle("chart+", [60, 200, 500]);
    if (table) table.scrollTop = Math.max(0, Math.round(${wanted} + thead - axis));
    frames.push(snap("table-write"));
    await settle("table+", [200, 500]);
    if (chart) chart.scrollTop = ${wanted};
    frames.push(snap("chart-rewrite"));
    await settle("rewrite+", [200, 500]);
    document.removeEventListener("scroll", note, true);
    return {
      frames,
      events,
      extents: {
        chart: chart ? { client: chart.clientHeight, scroll: chart.scrollHeight, max: chart.scrollHeight - chart.clientHeight } : null,
        table: table ? { client: table.clientHeight, scroll: table.scrollHeight, max: table.scrollHeight - table.clientHeight } : null,
        axis: round(axis),
        thead: round(thead),
      },
    };
  })()`, { awaitPromise: true });
}

/**
 * Draws one relationship from a source bar edge to a target bar edge with
 * native pointer events, reading the live hint before release.
 *
 * The Gantt pane scrolls vertically (`.cp-gantt-chart`); at 1280x720 a bar can
 * sit half outside the clip, where native hit testing legitimately ignores it.
 * `placeRowsInBand` puts both ends inside the visible band before anything is
 * measured, and the edge asserts below fail loudly if a gesture point still lands
 * outside the pane - on both axes, because the pane scrolls horizontally too and a
 * drag near its right edge scrolls the timeline.
 *
 * The source press goes inside the drag handle's own strip, and only after a column of that strip is shown
 * to resolve back to the handle; see `handleCentre` for the stacking rule that lets an arrow's hit stroke
 * take a bar's edge, and for why a handle that reaches nothing is refused instead of being reported as a
 * gesture that failed. The release point stays on the target's bar edge because a drop is resolved from the
 * row under the pointer, not from the target's handle.
 */
async function drawRelationship(page, { from, fromEdge, to, toEdge }) {
  /* Rows farther apart than one band cannot both be shown; the placement says so and the edge asserts
   * below then name the row that is unreachable instead of the gesture that never reached it. */
  const placement = await placeRowsInBand(page, [from, to]);
  if (!placement.ok || placement.stable === false) {
    log(`placement ${from}/${to}: ${placement.reason ?? "the band held the rows but not the offset"} ` +
      `(scrollTop ${placement.before} -> ${placement.after} of max ${placement.max}, wanted ${placement.wanted} ` +
      `from the range [${placement.lo},${placement.hi}], held ${placement.tries ? placement.tries > 1 : false})`);
    /* Which value is the truth, and what took it? The write, the frame after it, and the turns the app's own
     * scroll mirror and repaint get are sampled here together with every `scroll` event the document sees, so
     * the artifact names the offender instead of the harness guessing at it. */
    log(`band trail ${JSON.stringify(await scrollTrail(page, [from, to], placement.wanted))}`);
  }
  await sleep(250);
  const rects = await barRects(page, [from, to]);
  assert(rects[from], `source bar ${from} is missing`);
  assert(rects[to], `target bar ${to} is missing`);
  const pane = await page.evaluate(`(() => { const c = document.querySelector(".cp-gantt-chart").getBoundingClientRect(); return { top: c.top, bottom: c.bottom, left: c.left, right: c.right }; })()`);
  const source = rects[from];
  const target = rects[to];
  /* The source press goes on the handle, not on a point derived from the bar: see `handleCentre` for why
   * the bar's own edge is not always the strip. The release point stays on the target's bar edge because a
   * drop is resolved from the row under the pointer, not from the target's handle. */
  const sourceHandle = await handleCentre(page, from, fromEdge);
  assert(sourceHandle, `${from} exposes no ${fromEdge} link handle to drag from`);
  assert(sourceHandle.owns, `the ${from} ${fromEdge} handle reaches no pixel of its own strip: ${sourceHandle.topElement} is on top at ${sourceHandle.x},${sourceHandle.y} across all ${sourceHandle.columnsTried} columns tested (edge=${sourceHandle.topEdge} owner=${sourceHandle.topOwner})`);
  const sx = sourceHandle.x;
  const sy = sourceHandle.y;
  const tx = Math.round((toEdge === "start" ? target.left + 2 : target.right - 2) * 10) / 10;
  const ty = Math.round(((target.top + target.bottom) / 2) * 10) / 10;
  assert(sy > pane.top && sy < pane.bottom, `source edge y=${sy} is outside the Gantt pane ${JSON.stringify(pane)}`);
  assert(ty > pane.top && ty < pane.bottom, `target edge y=${ty} is outside the Gantt pane ${JSON.stringify(pane)}`);
  /* The band scrolls horizontally too, and in the RTL direction the earliest bar can sit outside it, so a
   * press computed from the bar's own rect can land on empty viewport and surface as "the drag did not
   * start on the bar edge" - which blames the gesture for a measurement that was never on screen. Name the
   * off-band edge instead of scrolling it into view: scenario 10 draws in RTL to see whether the product
   * keeps a bar reachable there, and silently re-scrolling would hide exactly that. */
  assert(sx > pane.left && sx < pane.right, `source edge x=${sx} is outside the Gantt pane ${JSON.stringify(pane)} (${from} ${fromEdge})`);
  assert(tx > pane.left && tx < pane.right, `target edge x=${tx} is outside the Gantt pane ${JSON.stringify(pane)} (${to} ${toEdge})`);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: sx, y: sy, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: sx, y: sy, button: "left", buttons: 1, clickCount: 1 });
  await sleep(60);
  for (let step = 1; step <= 6; step += 1) {
    const x = sx + ((tx - sx) * step) / 6;
    const y = sy + ((ty - sy) * step) / 6;
    await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10, button: "left", buttons: 1 });
    await sleep(45);
  }
  await sleep(150);
  const during = await dragState(page);
  const writesAtRelease = relationshipWrites.length;
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: tx, y: ty, button: "left", buttons: 0, clickCount: 1 });
  await sleep(1200);
  /* A draw that paints no new arrow is only explicable if the artifact says whether the client asked the
   * server for it. Scenario 04 once reached the release with a live SS hint and still found 15 arrows, and
   * the timeout text could only quote the network - which could not tell a refused POST from one that was
   * never sent. So the writes this gesture caused are named here, method and url, including "none". */
  const caused = relationshipWrites.slice(writesAtRelease);
  log(`draw ${from}:${fromEdge}→${to}:${toEdge} released at ${tx},${ty} (hint ${JSON.stringify(during.hintType ?? null)}, target ${during.targetRow ?? "none"}) sent ${
    caused.length ? caused.map((write) => `${write.method} ${write.url}`).join(" ") : "no relationship write"
  }`);
  return { source: { x: sx, y: sy }, target: { x: tx, y: ty }, during, writes: caused };
}

/**
 * A point on the rendered arrow hit band for the given relationship, or null when none is reachable.
 *
 * Two things make an arrow unpickable that a user would call clickable, and both are measured here rather
 * than assumed. First the band: `.cp-gantt-chart` clips (`overflow: auto`, `styles.css:6339`), so an arrow
 * that runs to a row below the visible band has most of its stroke outside the pane - measured for the
 * A130→A170 arrow drawn in scenario 02, whose lower half sits under the pane's bottom edge until the chart
 * is scrolled, and `scrollTop` is not part of the saved layout, so after scenario 06's reload the band is
 * back at the top. So the arrow's own endpoint rows are brought into the band with the same scroller math
 * `placeRowsInBand` uses, then the geometry is read. Second the sampling: seven fixed fractions were a bet
 * about where a long polyline is uncovered, and where two arrows cross the upper stroke takes the press
 * (`svg.cp-gantt-links` children paint in DOM order). The walk now steps outwards from the middle in
 * ~2 % increments and takes the first point whose top element belongs to this relationship.
 */
async function linkPoint(page, relationshipId) {
  const ends = await page.evaluate(`(() => {
    const path = [...document.querySelectorAll("#cp-gantt [data-gantt-link]")]
      .find((item) => item.getAttribute("data-gantt-link") === ${JSON.stringify(relationshipId)});
    if (!path) return null;
    return { from: path.getAttribute("data-link-from"), to: path.getAttribute("data-link-to") };
  })()`);
  if (!ends) return null;
  const ids = [ends.from, ends.to].filter(Boolean);
  const band = ids.length ? await placeRowsInBand(page, ids) : { ok: false, stable: false, reason: "the arrow names no endpoint rows" };
  const point = await page.evaluate(`(() => {
    const path = [...document.querySelectorAll("#cp-gantt [data-gantt-link]")]
      .find((item) => item.getAttribute("data-gantt-link") === ${JSON.stringify(relationshipId)});
    if (!path) return null;
    let length = 0;
    try { length = path.getTotalLength(); } catch { return null; }
    const matrix = path.getScreenCTM();
    if (!length || !matrix) return null;
    for (let step = 0; step <= 22; step += 1) {
      const offset = step / 45;
      for (const fraction of offset === 0 ? [0.5] : [0.5 + offset, 0.5 - offset]) {
        const local = path.getPointAtLength(length * fraction);
        const x = Math.round(local.x * matrix.a + local.y * matrix.c + matrix.e);
        const y = Math.round(local.x * matrix.b + local.y * matrix.d + matrix.f);
        if (x < 1 || y < 1 || x >= innerWidth - 1 || y >= innerHeight - 1) continue;
        const hit = document.elementFromPoint(x, y);
        const owner = hit?.closest?.("[data-gantt-link],[data-gantt-link-hit]");
        const ownerId = owner?.getAttribute("data-gantt-link") ?? owner?.getAttribute("data-gantt-link-hit");
        if (ownerId === ${JSON.stringify(relationshipId)}) return { x, y };
      }
    }
    return null;
  })()`);
  return point ? { ...point, band } : null;
}

/**
 * Why a walk failed, in the browser's own words. Called only when `linkPoint` finds nothing, so the run
 * stays quiet while the arrows are pickable. It reports the arrow's geometry (path length, the screen CTM
 * that maps its local units to pixels, its own hit paths, the chart's scroll position) and then, for
 * eleven fractions walked along the path, where each sample lands, whether that point is inside the
 * viewport, and what `elementFromPoint` and the four-deep `elementsFromPoint` stack actually return
 * there. That names the element taking the pixel - another arrow's 8px hit stroke, a bar, a panel - which
 * is what the assert then quotes instead of a bare "no reachable pixel".
 */
async function arrowTrace(page, relationshipId) {
  return page.evaluate(`(() => {
    const id = ${JSON.stringify(relationshipId)};
    const path = [...document.querySelectorAll("#cp-gantt [data-gantt-link]")].find((item) => item.getAttribute("data-gantt-link") === id);
    if (!path) return { id, missing: true };
    const chart = document.querySelector("#cp-gantt .cp-gantt-chart");
    const svg = document.querySelector("#cp-gantt svg.cp-gantt-links");
    const own = [...document.querySelectorAll("#cp-gantt [data-gantt-link-hit]")].filter((item) => item.getAttribute("data-gantt-link-hit") === id);
    const allHits = [...document.querySelectorAll("#cp-gantt [data-gantt-link-hit]")].map((item) => item.getAttribute("data-gantt-link-hit"));
    const name = (el) => el ? el.tagName + "." + (el.getAttribute("class") || "").slice(0, 26) + (el.getAttribute("data-gantt-link") ? "[link]" : "") + (el.getAttribute("data-gantt-link-hit") ? "[hit]" : "") : null;
    let length = 0;
    try { length = path.getTotalLength(); } catch { return { id, missing: false, error: "no getTotalLength" }; }
    const matrix = path.getScreenCTM();
    const samples = [];
    if (matrix) {
      for (let step = 0; step <= 10; step += 1) {
        const fraction = Math.min(0.98, 0.02 + step / 11);
        const local = path.getPointAtLength(length * fraction);
        const x = Math.round(local.x * matrix.a + local.y * matrix.c + matrix.e);
        const y = Math.round(local.x * matrix.b + local.y * matrix.d + matrix.f);
        samples.push({
          f: Math.round(fraction * 100) / 100,
          x,
          y,
          vp: x > 0 && y > 0 && x < innerWidth && y < innerHeight,
          top: name(document.elementFromPoint(x, y)),
          topId: document.elementFromPoint(x, y)?.getAttribute("data-gantt-link-hit") ?? document.elementFromPoint(x, y)?.getAttribute("data-gantt-link") ?? null,
          stack: (document.elementsFromPoint(x, y) || []).slice(0, 4).map(name),
        });
      }
    }
    const box = path.getBoundingClientRect();
    const c = chart?.getBoundingClientRect?.();
    return {
      id,
      from: path.getAttribute("data-link-from"),
      to: path.getAttribute("data-link-to"),
      length: Math.round(length * 10) / 10,
      box: [Math.round(box.left), Math.round(box.top), Math.round(box.right), Math.round(box.bottom)],
      ctm: matrix ? { a: matrix.a, d: matrix.d, e: Math.round(matrix.e), f: Math.round(matrix.f) } : null,
      ownHits: own.map((item) => Math.round(item.getTotalLength() * 10) / 10),
      hitIds: allHits.slice(0, 6),
      hitTotal: allHits.length,
      svg: svg ? { w: Math.round(svg.getBoundingClientRect().width), h: Math.round(svg.getBoundingClientRect().height), z: getComputedStyle(svg).zIndex, pe: getComputedStyle(svg).pointerEvents } : null,
      chart: c ? { top: Math.round(c.top), bottom: Math.round(c.bottom), client: chart.clientHeight, scroll: chart.scrollHeight, scrollTop: Math.round(chart.scrollTop) } : null,
      samples,
    };
  })()`);
}

async function rightClickAt(page, x, y) {
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "right", buttons: 2, clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "right", buttons: 0, clickCount: 1 });
  await sleep(250);
}

/** What owns a pixel, and which object the app's own hit-test would resolve it to. */
async function pixelAt(page, x, y) {
  return page.evaluate(`(() => {
    const name = (el) => el ? el.tagName + "." + (el.getAttribute("class") || "").slice(0, 26) + (el.getAttribute("data-gantt-link") ? "[link]" : "") + (el.getAttribute("data-gantt-link-hit") ? "[hit]" : "") : null;
    const top = document.elementFromPoint(${x}, ${y});
    const linkOwner = top?.closest?.("[data-gantt-link],[data-gantt-link-hit]") ?? null;
    const rowOwner = top?.closest?.("#cp-gantt [data-gantt-activity-id]") ?? null;
    const barOwner = top?.closest?.("[data-gantt-bar-primary]") ?? null;
    return {
      top: name(top),
      linkId: linkOwner?.getAttribute("data-gantt-link") ?? linkOwner?.getAttribute("data-gantt-link-hit") ?? null,
      rowId: rowOwner?.getAttribute("data-gantt-activity-id") ?? null,
      bar: Boolean(barOwner),
      stack: (document.elementsFromPoint(${x}, ${y}) || []).slice(0, 5).map(name),
    };
  })()`);
}

async function openArrowMenu(page, relationshipId, presetPoint = null) {
  // A caller that already measured a reachable pixel (reachableDrawnArrow) hands it over, but a repaint
  // or the chart's own scroll sync can have moved the arrow since, and right-clicking a stale pixel would
  // open a row or bar menu instead. So the handover is re-checked against the arrow's own id first and a
  // fresh walk replaces it if the pixel no longer answers to this relationship.
  let point = presetPoint;
  let origin = "preset";
  if (point) {
    const stillOurs = await page.evaluate(`(() => {
      const hit = document.elementFromPoint(${point.x}, ${point.y});
      const owner = hit?.closest?.("[data-gantt-link],[data-gantt-link-hit]");
      return (owner?.getAttribute("data-gantt-link") ?? owner?.getAttribute("data-gantt-link-hit")) === ${JSON.stringify(relationshipId)};
    })()`);
    if (!stillOurs) {
      origin = "preset-stale";
      point = null;
    }
  }
  if (!point) {
    origin = "fresh-walk";
    point = await linkPoint(page, relationshipId);
  }
  if (!point) {
    log(`no reachable pixel on ${relationshipId} (${origin}); ${JSON.stringify(await arrowTrace(page, relationshipId))}`);
  }
  assert(point, `no reachable pixel on the ${relationshipId} arrow, after bringing its endpoint rows into the band (see linkPoint)`);
  const atPress = await pixelAt(page, point.x, point.y);
  await rightClickAt(page, point.x, point.y);
  const menu = await page.evaluate(`(() => {
    const menu = document.querySelector(".cp-context-menu");
    if (!menu) return null;
    return {
      commands: [...menu.querySelectorAll("[data-activity-menu-command]")].map((item) => item.getAttribute("data-activity-menu-command")),
      labels: [...menu.querySelectorAll("[data-activity-menu-command]")].map((item) => (item.textContent || "").trim()),
    };
  })()`);
  assert(menu, `the relationship menu did not open for ${relationshipId}`);
  if (!menu.commands.includes("relationship-edit")) {
    log(`the ${origin} pixel ${point.x},${point.y} for ${relationshipId} opened ${JSON.stringify(menu.commands)}; at that pixel ${JSON.stringify(atPress)}`);
  }
  return menu;
}

async function clickMenuCommand(page, command) {
  const clicked = await page.evaluate(`(() => {
    const item = document.querySelector('[data-activity-menu-command="${command}"]');
    if (!item || item.disabled) return false;
    item.click();
    return true;
  })()`);
  assert(clicked, `menu command ${command} is missing or disabled`);
  await sleep(500);
}

async function findLinkByEnds(page, from, to) {
  const state = await linksState(page);
  return state.links.find((link) => link.from === from && link.to === to) ?? null;
}

/*
 * The four arrows scenarios 02-05 draw themselves, in drawing order. Scenarios 07 and 08 need one stored
 * relationship whose own hit path still answers `elementFromPoint`, and a probe run against scenarios 01-06
 * (`/d/Temp/l5-work/leg07-probe2.log`) measured that A130→A170 offers no such pixel even with its endpoint
 * rows in the band: every sample along its 339-unit path reports `path.cp-gantt-link-hit`, and the
 * `elementsFromPoint` stack there lists *two* hit paths - a later-drawn arrow's 8px stroke
 * (`apps/web/public/styles.css:6508`, drawn after ours in the same `svg.cp-gantt-links` layer) paints above
 * ours where the two share the vertical lane out of A130's finish (x≈977) and the horizontal run into A170's
 * start (y≈494). That is a Gantt hit-priority defect in the product, not in the gesture, and it is booked
 * for an owner decision. Until it is fixed the witness must not quietly edit or delete some other arrow than
 * the one it names, so this tries the suite's own drawn arrows, keeps the first one that really answers, and
 * records the ones that offered no pixel so the artifact says which arrows are unpickable.
 */
const DRAWN_PAIRS = [
  ["A130", "A170"],
  ["A110", "A140"],
  ["A145", "A160"],
  ["A130", "A160"],
];

// Scenario 07 names the arrow it edited so scenario 08 cannot delete that same row.
let editedArrow = null;

async function reachableDrawnArrow(page, { exclude = [] } = {}) {
  const unreachable = [];
  for (const [from, to] of DRAWN_PAIRS) {
    const link = await findLinkByEnds(page, from, to);
    if (!link || exclude.includes(link.id)) continue;
    const point = await linkPoint(page, link.id);
    if (point) return { link, point, unreachable };
    const trace = await arrowTrace(page, link.id);
    log(`drawn arrow ${from}→${to} offers no reachable pixel: ${JSON.stringify({ length: trace.length, box: trace.box, scrollTop: trace.chart?.scrollTop, ownHits: trace.ownHits, topAtSamples: (trace.samples ?? []).map((sample) => `${sample.f}@${sample.x},${sample.y}${sample.vp ? "" : "(off-screen)"}=${sample.top}`) })}`);
    unreachable.push(`${from}→${to} (${link.id})`);
  }
  return { link: null, point: null, unreachable };
}

function unpickableMessage(action, result) {
  return `none of the arrows this suite drew offers a reachable pixel to ${action}: ${
    result.unreachable.length ? result.unreachable.join(", ") : "none of the drawn pairs is stored"
  }`;
}

/**
 * Sets one relationship's lag through the arrow menu - the only lag surface the shipped shell offers -
 * and waits for the arrow's own badge to confirm it. Scenario 07 proved this route for a combined
 * type-and-lag edit; scenarios 12 and 13 need the lag half on two arrows at a time, because the fact
 * under witness is what a *summed* lag looks like after a dissolve, and a 0 + 0 pair answers nothing.
 */
async function setRelationshipLag(page, relationshipId, lagValue) {
  const menu = await openArrowMenu(page, relationshipId);
  assert(menu.commands.includes("relationship-edit"), `arrow menu commands ${JSON.stringify(menu.commands)}`);
  await clickMenuCommand(page, "relationship-edit");
  const opened = await page.waitFor(
    `Boolean(document.querySelector('[data-relationship-edit-form="${relationshipId}"]'))`,
    `relationship editor for ${relationshipId}`,
    10000,
  );
  assert(opened, "the relationship editor did not open");
  await page.evaluate(`(() => {
    const form = document.querySelector('[data-relationship-edit-form="${relationshipId}"]');
    form.querySelector('[name="lag_value"]').value = ${JSON.stringify(lagValue)};
    form.querySelector('[name="lag_unit"]').value = "working-day";
    form.requestSubmit();
  })()`);
  const wanted = `+${lagValue}d`;
  let badge = null;
  for (let attempt = 0; attempt < 80; attempt += 1) {
    await sleep(200);
    const state = await linksState(page);
    badge = state.lagBadges.find((entry) => entry.relationshipId === relationshipId) ?? null;
    if (badge?.text === wanted) return badge.text;
  }
  throw new Error(`lag ${lagValue} never reached the arrow for ${relationshipId}: ${JSON.stringify(badge)}`);
}

/**
 * Reads the lag the server actually holds for one relationship, out of the editor the arrow menu opens,
 * without submitting it. A rejoin's lag badge is absent at zero, so a leg that has to prove "zero, not
 * merely unshown" has to ask the stored row - which is what the editor's own field is.
 */
async function relationshipLagValue(page, relationshipId) {
  const menu = await openArrowMenu(page, relationshipId);
  assert(menu.commands.includes("relationship-edit"), `arrow menu commands ${JSON.stringify(menu.commands)}`);
  await clickMenuCommand(page, "relationship-edit");
  const opened = await page.waitFor(
    `Boolean(document.querySelector('[data-relationship-edit-form="${relationshipId}"]'))`,
    `relationship editor for the rejoin ${relationshipId}`,
    10000,
  );
  assert(opened, "the relationship editor did not open for the rejoined arrow");
  return page.evaluate(`(() => {
    const field = document.querySelector('[data-relationship-edit-form="${relationshipId}"]')?.querySelector('[name="lag_value"]');
    if (!field) return null;
    return { raw: field.value, number: Number.parseFloat(field.value === "" ? "0" : field.value) };
  })()`);
}

/**
 * The Edit toolbar's Dissolve icon in whichever of the two painted states the row puts it in.
 * `workspace-toolbar-view.ts:85` emits `data-desktop-command` only for a button that is not disabled, and
 * `:118` gives a refused one `data-tool-disabled` plus its hidden reason - so "painted and refused, with
 * the reason Help's rule names" and "painted and live" are two different facts, and the walk has to read
 * both rather than accept any icon that exists.
 */
/**
 * The painted state of one tool-rail icon: whether it can be pressed, and the reason it prints when
 * it cannot. Read as DOM attributes rather than by clicking, because the claim under witness is what
 * the control *says* before anything is pressed - a disabled icon that lies about why is exactly the
 * decorative control line 5 exists to remove.
 */
async function railButtonState(page, commandId) {
  return page.evaluate(`(() => {
    const button = document.querySelector('[data-tool-rail-button][data-tool-command-id="' + ${JSON.stringify(commandId)} + '"]');
    if (!button) return { found: false };
    return {
      found: true,
      live: button.hasAttribute("data-desktop-command") && !button.hasAttribute("data-tool-disabled"),
      painted: button.getClientRects().length > 0,
      label: (button.getAttribute("aria-label") || "").trim(),
      reason: (button.querySelector(".cp-tool-reason")?.textContent || "").trim(),
      title: button.getAttribute("title") || "",
    };
  })()`);
}

async function dissolveButtonState(page) {
  return railButtonState(page, "edit.dissolve");
}

/** Marks or clears the Calculations box through Edit > User Preferences, presses OK, and reads the register back. */
async function setRetainLagPreference(page, mark) {
  const opened = await page.evaluate(`(() => {
    // The shell paints the command on the menu bar row and on a toolbar icon; only one of them is on
    // screen at a given moment, so click whichever is - the same rule ADM-004o's walk learned the hard way.
    const items = [...document.querySelectorAll('[data-desktop-command="dialog.user-preferences"]')];
    const item = items.find((el) => !el.disabled && el.getClientRects().length) ?? items.find((el) => !el.disabled);
    if (!item) return false;
    item.click();
    return true;
  })()`);
  assert(opened, "Edit > User Preferences is missing, hidden or disabled");
  const ready = await page.waitFor(`Boolean(document.querySelector(${JSON.stringify(PREF_FORM)}))`, "user preferences form", 60000);
  assert(ready, "the User Preferences dialog did not open");
  await sleep(400);
  const panel = await page.evaluate(`(() => {
    const fieldset = document.querySelector(${JSON.stringify(`${PREF_FORM} [data-preference-tab="calculations"]`)});
    const box = document.querySelector(${JSON.stringify(`${PREF_FORM} [name="userPrefs.calculations.retainLag"]`)});
    if (!fieldset || !box) return null;
    const read = {
      legend: (fieldset.querySelector("legend")?.textContent || "").trim(),
      boxes: fieldset.querySelectorAll("input, select, textarea").length,
      notes: [...fieldset.querySelectorAll("p")].map((node) => (node.textContent || "").trim()).filter(Boolean),
      before: box.checked,
    };
    if (box.checked !== ${mark}) box.click();
    read.after = box.checked;
    return read;
  })()`);
  assert(panel, 'the dialog renders no Calculations tab carrying a name="userPrefs.calculations.retainLag" box');
  assert(panel.after === mark, `the box refused the press: it was ${panel.before} and is still ${panel.after}`);
  await page.click(`${PREF_FORM} [data-dialog-ok]`);
  const closed = await page.waitFor(
    `(() => { const dialog = document.querySelector(${JSON.stringify(PREF_DIALOG)}); return !dialog || !dialog.open; })()`,
    "OK closed the User Preferences dialog",
    15000,
  );
  assert(closed, "OK left the dialog open, so it refused the record and stored nothing");
  const registers = await page.evaluate(`(() => {
    const keys = Object.keys(localStorage).filter((key) => key.startsWith(${JSON.stringify(PREF_STORAGE_PREFIX)}));
    return keys.map((key) => {
      const raw = localStorage.getItem(key) ?? "";
      let calculations = "unparseable";
      try { calculations = JSON.parse(raw).calculations ?? null; } catch { /* reported as unparseable */ }
      return { key, calculations };
    });
  })()`);
  assert(registers.length === 1, `OK left ${registers.length} preference registers behind: ${JSON.stringify(registers.map((entry) => entry.key))}`);
  assert(
    registers[0].calculations && registers[0].calculations.retainLag === mark,
    `the register holds ${JSON.stringify(registers[0].calculations)}, not retainLag ${mark}`,
  );
  return { panel, register: registers[0] };
}

/** Selects a grid row and waits until the shell itself marks that row as the selected one. */
async function selectActivity(page, activityId) {
  const clicked = await page.evaluate(`(() => {
    const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="' + ${JSON.stringify(activityId)} + '"]');
    if (!row) return false;
    row.click();
    return true;
  })()`);
  assert(clicked, `the activity grid holds no row ${activityId} to select`);
  const selected = await page.waitFor(
    `document.querySelector('#cp-activity-grid tbody tr[data-activity-id=${JSON.stringify(activityId)}]')?.getAttribute("aria-selected") === "true"`,
    `${activityId} marked as the selected activity`,
    10000,
  );
  assert(selected, `clicking row ${activityId} never made it the selected activity`);
  await sleep(300);
}

/**
 * The arrows the painted network attaches to one row, split into the two halves Help's Dissolve rule asks
 * about (pages.txt:11287-11288: the command needs a predecessor and a successor). Read off the drawn
 * arrows rather than from a list typed here, so no leg can quietly assert against a topology the served
 * preview does not hold - which is exactly how the first draft of these two legs chose a row the fixture
 * never links at all, and only the served browser caught it.
 */
async function linkHalves(page, activityId) {
  return page.evaluate(`(() => {
    const paths = [...document.querySelectorAll("#cp-gantt [data-gantt-link]")];
    const half = (side, other) => paths
      .filter((path) => path.getAttribute("data-link-" + side) === ${JSON.stringify(activityId)})
      .map((path) => ({
        id: path.getAttribute("data-gantt-link"),
        other: path.getAttribute("data-link-" + other),
        type: path.getAttribute("data-link-type"),
      }));
    return { predecessors: half("to", "from"), successors: half("from", "to") };
  })()`);
}

/** The row the shell itself marks as selected, which is what the toolbar icon's state is computed from. */
async function selectedActivityId(page) {
  return page.evaluate(`document.querySelector('#cp-activity-grid tbody tr[aria-selected="true"]')?.getAttribute("data-activity-id") ?? null`);
}

/**
 * Runs Dissolve the way the shell offers it, preferring the Edit toolbar's icon and falling back to the
 * Edit menu row only if the rail paints nothing. Records which carrier answered, because the toolbar row
 * and the menu row are booked as separate verdicts and a walk that silently used the menu would book the
 * toolbar on the menu's evidence.
 */
async function pressDissolve(page) {
  const rail = await dissolveButtonState(page);
  if (rail.found && rail.painted) {
    assert(rail.live, `the Edit toolbar's Dissolve icon is refused on a row that has both halves: ${JSON.stringify(rail)}`);
    const clicked = await page.evaluate(`(() => {
      const button = document.querySelector(${JSON.stringify(DISSOLVE_BUTTON)});
      if (!button || button.disabled) return false;
      button.click();
      return true;
    })()`);
    assert(clicked, "the painted Dissolve icon took no click");
    return { carrier: "edit-toolbar", button: rail };
  }
  const viaMenu = await page.evaluate(`(() => {
    document.querySelector('[data-desktop-menu="edit"]')?.click();
    const row = document.querySelector('[data-desktop-item="edit.dissolve"]');
    if (!row) return { ok: false, detail: "the shell paints no Edit > Dissolve row" };
    if (row.disabled) return { ok: false, detail: row.getAttribute("title") || "disabled" };
    row.click();
    return { ok: true, detail: row.getAttribute("title") || "" };
  })()`);
  assert(viaMenu.ok, `neither the Edit toolbar icon nor the Edit menu row can run Dissolve: ${JSON.stringify({ rail, viaMenu })}`);
  return { carrier: "edit-menu", button: rail, menu: viaMenu };
}

/** Captures the confirmation the command raises and answers it, the way a user reading it would. */
async function captureConfirmations(page) {
  await page.evaluate(`(() => {
    window.__dissolveConfirms = [];
    window.confirm = (message) => { window.__dissolveConfirms.push(String(message)); return true; };
    return true;
  })()`);
}

/** The dissolve document the browser actually sent, oldest first, with its body parsed. */
function dissolveWriteBodies(since) {
  return dissolveWrites.slice(since).map((write) => {
    let body = null;
    try { body = JSON.parse(write.postData || "null"); } catch { /* reported as null below */ }
    // The network reports the absolute URL of the page's own origin; the route the server matches, and
    // the thing the contract says something about, is the path.
    let path = write.url;
    try { path = new URL(write.url).pathname; } catch { /* reported as the raw string below */ }
    return { method: write.method, url: path, body };
  });
}

async function waitForRowGone(page, activityId, label) {
  // Dissolve is a three-call round trip before the grid can answer: the activity's current revision is
  // read, the dissolve is posted, and the whole project is re-read before the row is repainted
  // (`main.ts`'s `edit.dissolve` then `refreshWorkspaceAfterWbsMutation`). On a cold preview database the
  // served page needed measured seconds for it, so the wait is sized for the slowest honest path; the
  // diagnostics below are what distinguish a slow write from a refused one.
  // `page.waitFor` throws on its own deadline, so the wait is guarded: the reason the leg failed is more
  // useful than the fact that it ran out of time.
  let gone = false;
  try {
    gone = await page.waitFor(
      `!document.querySelector('#cp-activity-grid tbody tr[data-activity-id=${JSON.stringify(activityId)}]')`,
      `${label}: row ${activityId} removed from the grid`,
      45000,
    );
  } catch {
    gone = false;
  }
  if (gone) return;
  // A dissolve that never landed is nearly always a refusal the app printed - a revision conflict, a
  // server precondition, a confirmation nobody answered - rather than a click that missed, and the
  // notice is the only surface that says which. Naming it here is the difference between a witness
  // that reports a defect and one that reports a timeout.
  const why = await page.evaluate(`(() => {
    const notice = document.querySelector("[data-activity-operation-notice]");
    return {
      notice: notice ? (notice.textContent || "").trim().slice(0, 220) : null,
      noticeState: notice?.dataset.state ?? null,
      openDialogs: [...document.querySelectorAll("dialog")].filter((item) => item.open).map((item) => item.dataset.desktopDialog ?? "?"),
      confirms: window.__dissolveConfirms ?? null,
      selection: document.querySelector('#cp-activity-grid tbody tr[aria-selected="true"]')?.getAttribute("data-activity-id") ?? null,
    };
  })()`);
  assert(false, `the dissolved row ${activityId} is still standing in the grid: ${JSON.stringify({ label, ...why, writes: dissolveWriteBodies(0) })}`);
}

function assertNoScheduleWrites(label) {
  const writes = scheduleWrites.splice(0);
  assert(writes.length === 0, `${label}: relationship gestures wrote schedule/activity data: ${writes.map((item) => `${item.method} ${item.url}`).join(", ")}`);
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    const record = writesByRequestId.get(params.requestId);
    if (record && record.status === undefined) {
      record.status = params.response?.status ?? null;
      record.contentType = params.response?.mimeType ?? null;
    }
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Network.loadingFinished", async (params) => {
    const record = writesByRequestId.get(params.requestId);
    if (!record || record.response !== undefined) return;
    // Best effort: a body the browser has already dropped must not turn an instrument gap into a red leg.
    try {
      const fetched = await page.cdp.send("Network.getResponseBody", { requestId: params.requestId });
      record.response = fetched?.base64Encoded ? "(base64)" : (fetched?.body ?? "").slice(0, 260);
    } catch {
      record.response = null;
    }
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "GET";
    const url = params.request?.url ?? "";
    if (method === "GET" || method === "HEAD" || !url.includes("/api/")) return;
    if (url.endsWith("/dissolve")) {
      // The dissolve is an activity write, so it stays in `scheduleWrites` for every rule that counts
      // those, and it is kept whole here as well because its body is what scenarios 12 and 13 assert.
      const record = { method, url, postData: params.request?.postData ?? null };
      dissolveWrites.push(record);
      scheduleWrites.push({ method, url });
      writesByRequestId.set(params.requestId, record);
      return;
    }
    if (url.includes("/p6/relationships")) {
      const record = { method, url, postData: params.request?.postData ?? null };
      relationshipWrites.push(record);
      writesByRequestId.set(params.requestId, record);
      return;
    }
    if (url.includes("/p6/schedule/") || url.includes("/activities/")) {
      const record = { method, url };
      scheduleWrites.push(record);
      writesByRequestId.set(params.requestId, record);
    }
  });

  const report = {
    contract: "cubi-activity-relationships-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  function writeReport() {
    report.scenarios = scenarios;
    report.relationshipWrites = relationshipWrites;
    report.dissolveWrites = dissolveWrites;
    report.scheduleWrites = scheduleWrites;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    stampWitnessReport(report, scenarios);
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, `${suiteName}.json`), json);
    writeFileSync(join(evidenceDir, `${suiteName}.json`), json);
  }

  try {
    await setViewport(page, 1366, 768);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const plannerClicked = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(plannerClicked, "Planner login button is missing");
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1800);

    /* The locale is a precondition of this suite's own evidence, not an environment detail: scenarios
     * 01-09 name their artifacts `-en-` and only scenarios 10 and 11 switch to fa and to 1920.
     * `main.ts::getInitialLocale` takes the remembered preference and otherwise detects
     * `navigator.language`, so a browser reporting fa brings the workspace up RTL - measured at boot as
     * `navigator.language fa`, `documentElement.dir rtl`, `.cp-gantt-chart` computed direction rtl and the
     * language selector holding fa. The bars keep a left-to-right time axis inside that RTL container, so
     * the container rests at its right edge and the earliest activities fall outside the band: at
     * 1366x768 with `.cp-gantt-chart` at scrollLeft 0 and clientWidth 635 over scrollWidth 808, the band
     * measured 40..675 while A100 measured left -130 / right -120, A110 -114..-92 and A120 -81..-26.
     * Scenario 02 then pressed a bar edge that was not on screen and reported
     * `the drag did not start on the bar edge` about a bar the operator could not see. The bars are not
     * unreachable - the container's own RTL scroll range reaches them, since scrollLeft -173 put A100 at
     * 43..53 inside the band - so the harness has no RTL clipping to expose here, only a locale it failed
     * to pin. Pin the locale the scenarios claim before anything is measured, the same call scenarios 10
     * and 11 use, and let scenario 10 be the one that measures RTL on a viewport wide enough to fit it. */
    await setLanguage(page, "en");

    await scenario("01", "the persisted network draws every arrow with its stored type and exposes drag handles", async () => {
      const initial = await waitForLinks(page, 15, "initial relationship arrows");
      const types = new Set(initial.links.map((link) => link.type));
      assert([...types].every((type) => ["FS", "SS", "FF", "SF"].includes(type)), `unexpected type in ${JSON.stringify([...types])}`);
      assert(types.has("FS") && types.has("SS"), `stored fixture types are ${JSON.stringify([...types])}`);
      assert(initial.edgeHandles === initial.primaryBars * 2, `${initial.edgeHandles} edge handles for ${initial.primaryBars} primary bars`);
      assert(!initial.hiddenLayer, "the relationship layer is hidden at rest");
      assert(initial.lagBadges.length === 1 && initial.lagBadges[0].text === "+5d", `existing lag badge is ${JSON.stringify(initial.lagBadges)}`);
      assertNoScheduleWrites("loading the network");
      await capture(page, "01-persisted-arrows-en-1366");
      return { links: initial.count, types: [...types].sort(), edgeHandles: initial.edgeHandles, primaryBars: initial.primaryBars, lagBadges: initial.lagBadges };
    });

    await scenario("02", "drawing finish→start creates an FS relationship with a live type hint", async () => {
      const postsBefore = relationshipWrites.filter((write) => write.method === "POST").length;
      // Escape must abandon a drag without persisting anything.
      const abortHandle = await handleCentre(page, "A110", "finish");
      assert(abortHandle, "A110 exposes no finish handle to abort a drag from");
      assert(abortHandle.owns, `the A110 finish handle reaches no pixel of its own strip: ${abortHandle.topElement} is on top at ${abortHandle.x},${abortHandle.y} across all ${abortHandle.columnsTried} columns tested (edge=${abortHandle.topEdge} owner=${abortHandle.topOwner})`);
      const ax = abortHandle.x;
      const ay = abortHandle.y;
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: ax, y: ay, button: "none", buttons: 0 });
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: ax, y: ay, button: "left", buttons: 1, clickCount: 1 });
      await sleep(60);
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: ax + 40, y: ay + 20, button: "left", buttons: 1 });
      await sleep(80);
      /* Without this the Escape assert below passes on a drag that never began, which would prove nothing
       * about Escape while reading as a green leg. */
      const started = await dragState(page);
      assert(started.active, `the abort gesture never started a drag to abandon: ${JSON.stringify(started)}`);
      await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
      await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
      await sleep(120);
      const aborted = await dragState(page);
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: ax + 40, y: ay + 20, button: "left", buttons: 0, clickCount: 1 });
      await sleep(400);
      assert(!aborted.active && aborted.previewType === null && aborted.hintType === null, `Escape left the drag active: ${JSON.stringify(aborted)}`);
      assert(relationshipWrites.filter((write) => write.method === "POST").length === postsBefore, "Escape still persisted a relationship");
      /* A130 → A170, not the first pair in the dataset. Scenario 02 used to draw A100 → A120, and A100 is
       * the one bar whose finish handle the product will not hand over: its own outgoing FS arrow starts at
       * `data-link-from-x="0"` (A100's finish is the content's left edge), so the arrow's 8 px hit stroke
       * lies across the handle and, for the reason `handleCentre` documents, the stroke wins the pixel. On
       * 2026-12-24 the lane that arrow leaves on happened to clear A100's 7 px strip and the leg passed;
       * the lane comes from the seeded dates, so the pair was only ever true for one week of the calendar.
       * A130's finish and A170's row sit inside the band with handles that own their pixels, A130 → A170 is
       * not in the fixture, and neither row is one scenarios 08, 10, 12 or 13 reshapes. */
      const drawn = await drawRelationship(page, { from: "A130", fromEdge: "finish", to: "A170", toEdge: "start" });
      assert(drawn.during.active, "the drag did not start on the bar edge");
      assert(drawn.during.previewType === "FS", `preview type is ${drawn.during.previewType}`);
      assert(drawn.during.hintVisible && drawn.during.hintType === "FS", `hint is ${JSON.stringify(drawn.during)}`);
      assert(/^FS — Finish to Start$/.test(drawn.during.hintText), `hint text is ${JSON.stringify(drawn.during.hintText)}`);
      assert(drawn.during.targetRow === "A170", `highlighted target is ${drawn.during.targetRow}`);
      assert(drawn.during.startY !== null, "the preview has no source position");
      const after = await waitForLinks(page, 16, "FS creation");
      const created = after.links.find((link) => link.from === "A130" && link.to === "A170");
      assert(created && created.type === "FS", `created link is ${JSON.stringify(created)}`);
      const posts = relationshipWrites.filter((write) => write.method === "POST");
      const post = posts[postsBefore] ?? null;
      assert(posts.length === postsBefore + 1 && post, `relationship POSTs ${JSON.stringify(posts)}`);
      const payload = JSON.parse(post.postData || "{}");
      assert(payload.predecessor_id === "A130" && payload.successor_id === "A170", `POST payload ${post.postData}`);
      assert(payload.relationship_type === "FS" && payload.lag_value === "0" && payload.lag_unit === "working-day", `POST payload ${post.postData}`);
      assertNoScheduleWrites("drawing FS");
      await capture(page, "02-drag-hint-fs-en-1366");
      return { during: drawn.during, relationshipId: created.id, post: payload };
    });

    await scenario("03", "drawing finish→finish creates an FF relationship", async () => {
      const drawn = await drawRelationship(page, { from: "A110", fromEdge: "finish", to: "A140", toEdge: "finish" });
      assert(drawn.during.previewType === "FF" && drawn.during.hintType === "FF", `FF hint state ${JSON.stringify(drawn.during)}`);
      const after = await waitForLinks(page, 17, "FF creation");
      const created = after.links.find((link) => link.from === "A110" && link.to === "A140");
      assert(created && created.type === "FF", `created link is ${JSON.stringify(created)}`);
      assertNoScheduleWrites("drawing FF");
      return { relationshipId: created.id, during: { hint: drawn.during.hintText, target: drawn.during.targetRow } };
    });

    await scenario("04", "drawing start→start creates an SS relationship", async () => {
      // A145 for the same reason scenario 02 moved off A100: A120's start strip is covered by the
      // incoming A110 → A120 arrow's hit stroke, measured 2026-12-31, while A145's owns its pixel.
      const drawn = await drawRelationship(page, { from: "A145", fromEdge: "start", to: "A160", toEdge: "start" });
      assert(drawn.during.previewType === "SS" && drawn.during.hintType === "SS", `SS hint state ${JSON.stringify(drawn.during)}`);
      const after = await waitForLinks(page, 18, "SS creation");
      const created = after.links.find((link) => link.from === "A145" && link.to === "A160");
      assert(created && created.type === "SS", `created link is ${JSON.stringify(created)}`);
      assertNoScheduleWrites("drawing SS");
      return { relationshipId: created.id, during: { hint: drawn.during.hintText, target: drawn.during.targetRow } };
    });

    await scenario("05", "drawing start→finish creates an SF relationship", async () => {
      // A130's start strip owns its pixel (measured 2026-12-31); A140's and A120's do not - an incoming
      // arrow's hit stroke lies across them, which is why this leg moved.
      const drawn = await drawRelationship(page, { from: "A130", fromEdge: "start", to: "A160", toEdge: "finish" });
      assert(drawn.during.previewType === "SF" && drawn.during.hintType === "SF", `SF hint state ${JSON.stringify(drawn.during)}`);
      const after = await waitForLinks(page, 19, "SF creation");
      const created = after.links.find((link) => link.from === "A130" && link.to === "A160");
      assert(created && created.type === "SF", `created link is ${JSON.stringify(created)}`);
      assertNoScheduleWrites("drawing SF");
      await capture(page, "03-drawn-four-types-en-1366");
      return { relationshipId: created.id, during: { hint: drawn.during.hintText, target: drawn.during.targetRow } };
    });

    await scenario("06", "every drawn relationship survives a full reload with its type and endpoint", async () => {
      await page.reload();
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
      await sleep(1500);
      const state = await waitForLinks(page, 19, "relationships after reload");
      const expected = [
        ["A130", "A170", "FS"],
        ["A110", "A140", "FF"],
        ["A145", "A160", "SS"],
        ["A130", "A160", "SF"],
      ];
      for (const [from, to, type] of expected) {
        const link = state.links.find((entry) => entry.from === from && entry.to === to);
        assert(link && link.type === type, `${from}→${to} after reload is ${JSON.stringify(link)}`);
      }
      assertNoScheduleWrites("reloading the drawn network");
      await capture(page, "04-persisted-after-reload-en-1366");
      return { links: state.count, expected };
    });

    await scenario("07", "the arrow context menu edits type and lag through optimistic revision", async () => {
      const target = await reachableDrawnArrow(page);
      assert(target.link, unpickableMessage("edit", target));
      if (target.unreachable.length) {
        log(`07 right-clicks ${target.link.from}→${target.link.to}; no reachable pixel on ${target.unreachable.join(", ")}`);
      }
      const created = target.link;
      // The edit has to change something: an arrow the suite already drew as SS cannot witness a
      // type edit, so the wanted type is whatever this arrow is not.
      const wantedType = created.type === "SS" ? "FS" : "SS";
      const patchesBefore = relationshipWrites.filter((write) => write.method === "PATCH").length;
      const menu = await openArrowMenu(page, created.id, target.point);
      assert(menu.commands.includes("relationship-edit") && menu.commands.includes("relationship-delete"), `arrow menu commands ${JSON.stringify(menu.commands)}`);
      assert(menu.commands.includes("relationship-predecessor") && menu.commands.includes("relationship-successor"), `arrow menu is missing navigation ${JSON.stringify(menu.commands)}`);
      await clickMenuCommand(page, "relationship-edit");
      const opened = await page.waitFor(
        `Boolean(document.querySelector('[data-relationship-edit-form="${created.id}"]'))`,
        "relationship editor from the arrow menu",
        10000,
      );
      assert(opened, "the relationship editor did not open");
      const saved = await page.evaluate(`(() => {
        const form = document.querySelector('[data-relationship-edit-form="${created.id}"]');
        if (!form) return "missing";
        form.querySelector('[name="relationship_type"]').value = ${JSON.stringify(wantedType)};
        form.querySelector('[name="lag_value"]').value = "2";
        form.querySelector('[name="lag_unit"]').value = "working-day";
        const revision = Number(form.getAttribute("data-relationship-revision"));
        form.requestSubmit();
        return revision;
      })()`);
      assert(typeof saved === "number" && saved > 0, `editor revision ${saved}`);
      let updated = null;
      for (let attempt = 0; attempt < 80; attempt += 1) {
        await sleep(200);
        updated = await linksState(page);
        const link = updated.links.find((entry) => entry.id === created.id);
        const badge = updated.lagBadges.find((entry) => entry.relationshipId === created.id);
        if (link?.type === wantedType && badge?.text === "+2d") break;
      }
      const edited = updated.links.find((entry) => entry.id === created.id);
      const badge = updated.lagBadges.find((entry) => entry.relationshipId === created.id);
      assert(edited?.type === wantedType, `edited arrow type is ${JSON.stringify(edited)}`);
      assert(badge?.text === "+2d", `edited lag badge is ${JSON.stringify(badge)}`);
      const patches = relationshipWrites.filter((write) => write.method === "PATCH");
      const patch = patches[patchesBefore] ?? null;
      assert(patches.length === patchesBefore + 1 && patch, `relationship PATCHes ${JSON.stringify(patches)}`);
      const payload = JSON.parse(patch.postData || "{}");
      assert(payload.expected_revision === saved, `PATCH expected_revision ${payload.expected_revision}, editor revision ${saved}`);
      assert(payload.relationship_type === wantedType && payload.lag_value === "2", `PATCH payload ${patch.postData}`);
      assertNoScheduleWrites("editing the relationship");
      await page.reload();
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after edit reload");
      await sleep(1500);
      const reloaded = await waitForLinks(page, 19, "edited relationship after reload");
      const persisted = reloaded.links.find((entry) => entry.id === created.id);
      const persistedBadge = reloaded.lagBadges.find((entry) => entry.relationshipId === created.id);
      assert(persisted?.type === wantedType && persistedBadge?.text === "+2d", `reloaded relationship is ${JSON.stringify(persisted)} / ${JSON.stringify(persistedBadge)}`);
      await capture(page, "05-edited-type-and-lag-en-1366");
      editedArrow = created.id;
      return { relationshipId: created.id, ends: `${created.from}→${created.to}`, unreachableArrows: target.unreachable, expectedRevision: saved, patch: payload, type: persisted.type, lag: persistedBadge.text };
    });

    await scenario("08", "the arrow context menu deletes only after confirmation and the removal persists", async () => {
      const target = await reachableDrawnArrow(page, { exclude: editedArrow ? [editedArrow] : [] });
      assert(target.link, unpickableMessage("delete", target));
      if (target.unreachable.length) {
        log(`08 right-clicks ${target.link.from}→${target.link.to}; no reachable pixel on ${target.unreachable.join(", ")}`);
      }
      const doomed = target.link;
      const deletesBefore = relationshipWrites.filter((write) => write.method === "DELETE").length;
      await page.evaluate("window.confirm = () => false");
      const menu = await openArrowMenu(page, doomed.id, target.point);
      assert(menu.commands.includes("relationship-delete"), `arrow menu commands ${JSON.stringify(menu.commands)}`);
      await clickMenuCommand(page, "relationship-delete");
      await sleep(600);
      const unchanged = await linksState(page);
      assert(unchanged.count === 19, `cancelled delete changed the network to ${unchanged.count}`);
      assert(relationshipWrites.filter((write) => write.method === "DELETE").length === deletesBefore, "a cancelled delete still sent DELETE");
      await page.evaluate("window.confirm = () => true");
      await openArrowMenu(page, doomed.id);
      await clickMenuCommand(page, "relationship-delete");
      await sleep(900);
      /* Scenario 08 once failed with the DELETE on the wire, no console error and the network still drawing
       * 19 arrows, and the artifact could not say who was wrong: the request was captured, the answer was not.
       * So the delete is now logged whole (status and body stamped by the network listeners) and the API is
       * asked the same question the screen answers. "The server still has the row" and "the re-read dropped it
       * but the Gantt kept painting it" need different fixes, and guessing which one to write is not a fix. */
      const deleteWrite = relationshipWrites.slice(deletesBefore).find((write) => write.method === "DELETE") ?? null;
      const listUrl = deleteWrite ? deleteWrite.url.replace(/\/[^/]+$/, "") : null;
      const serverView = listUrl
        ? await page.evaluate(`(async () => {
            const response = await fetch(${JSON.stringify(listUrl)}, { headers: { accept: "application/json" } });
            const text = await response.text();
            let ids = null;
            try {
              ids = (JSON.parse(text).relationships ?? []).map((row) => row.relationship_id ?? row.relationshipId ?? row.id ?? null);
            } catch {
              ids = null;
            }
            return { status: response.status, count: ids?.length ?? null, doomedStillListed: ids ? ids.includes(${JSON.stringify(doomed.id)}) : null, head: text.slice(0, 140) };
          })()`, { awaitPromise: true })
        : { status: null, count: null, doomedStillListed: null, head: "no DELETE request reached the network domain" };
      log(`08 confirmed delete: write ${JSON.stringify(deleteWrite)} | server ${JSON.stringify(serverView)}`);
      const after = await waitForLinks(page, 18, `delete of the ${doomed.from}→${doomed.to} relationship`);
      assert(!after.links.some((entry) => entry.id === doomed.id), "the deleted relationship still draws");
      assert(relationshipWrites.filter((write) => write.method === "DELETE").length === deletesBefore + 1, "no relationship DELETE was observed");
      assertNoScheduleWrites("deleting the relationship");
      await page.reload();
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after delete reload");
      await sleep(1500);
      const reloaded = await waitForLinks(page, 18, "deleted relationship after reload");
      assert(!reloaded.links.some((entry) => entry.id === doomed.id), "the deleted relationship returned after reload");
      await capture(page, "06-deleted-arrow-en-1366");
      return { relationshipId: doomed.id, ends: `${doomed.from}→${doomed.to}`, unreachableArrows: target.unreachable, remaining: reloaded.count };
    });

    await scenario("09", "relationship lines hidden also disable drawing and the gestures persist nothing", async () => {
      const writesBeforeHidden = relationshipWrites.length;
      await clickVisible(page, "[data-gantt-relationships-toggle]", "relationship lines toggle");
      const hidden = await page.waitFor(
        'document.querySelector("#cp-gantt .cp-gantt-links") === null && document.querySelectorAll("#cp-gantt [data-gantt-link-edge]").length === 0',
        "relationship lines hidden",
        10000,
      );
      assert(hidden, "hiding relationship lines left the layer or handles in place");
      const rects = await barRects(page, ["A150", "A190"]);
      assert(rects.A150 && rects.A190, "bars are missing with relationships hidden");
      const sx = Math.round(rects.A150.right - 2);
      const sy = Math.round((rects.A150.top + rects.A150.bottom) / 2);
      const tx = Math.round(rects.A190.left + 2);
      const ty = Math.round((rects.A190.top + rects.A190.bottom) / 2);
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: sx, y: sy, button: "none", buttons: 0 });
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: sx, y: sy, button: "left", buttons: 1, clickCount: 1 });
      await sleep(80);
      for (let step = 1; step <= 4; step += 1) {
        await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: Math.round(sx + ((tx - sx) * step) / 4), y: Math.round(sy + ((ty - sy) * step) / 4), button: "left", buttons: 1 });
        await sleep(45);
      }
      const during = await dragState(page);
      await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: tx, y: ty, button: "left", buttons: 0, clickCount: 1 });
      await sleep(700);
      assert(!during.active, "a relationship drag started while lines were hidden");
      assert(during.previewType === null && during.hintType === null, `hidden-layer drag produced ${JSON.stringify(during)}`);
      assert(relationshipWrites.length === writesBeforeHidden, `hidden-layer drag wrote relationships: ${JSON.stringify(relationshipWrites.slice(writesBeforeHidden))}`);
      const state = await linksState(page);
      assert(state.count === 0 && state.hiddenLayer, `hidden state is ${JSON.stringify({ count: state.count, hidden: state.hiddenLayer })}`);
      await clickVisible(page, "[data-gantt-relationships-toggle]", "relationship lines toggle back");
      await page.waitFor('Boolean(document.querySelector("#cp-gantt .cp-gantt-links"))', "relationship lines restored", 10000);
      const restored = await waitForLinks(page, 18, "relationships restored after toggling back");
      assertNoScheduleWrites("hidden relationship lines");
      return { hiddenCount: state.count, restored: restored.count, writes: relationshipWrites.length };
    });

    await scenario("10", "fa RTL at 1280 draws from the correct physical edges", async () => {
      await setViewport(page, 1280, 720);
      await setLanguage(page, "fa");
      const rtlPostsBefore = relationshipWrites.filter((write) => write.method === "POST").length;
      const drawn = await drawRelationship(page, { from: "A150", fromEdge: "finish", to: "A190", toEdge: "start" });
      assert(drawn.during.active, "the RTL drag did not start");
      assert(drawn.during.previewType === "FS", `RTL preview type is ${drawn.during.previewType}`);
      assert(drawn.during.hintType === "FS", `RTL hint type is ${drawn.during.hintType}`);
      assert(drawn.during.hintText.includes("پایان به شروع"), `RTL hint text is ${JSON.stringify(drawn.during.hintText)}`);
      const after = await waitForLinks(page, 19, "RTL relationship creation");
      const created = after.links.find((link) => link.from === "A150" && link.to === "A190");
      assert(created && created.type === "FS", `RTL created link is ${JSON.stringify(created)}`);
      assert(after.dir === "rtl", `document direction is ${after.dir}`);
      assert(after.overflow <= 1, `RTL layout overflows by ${after.overflow}px`);
      assertNoScheduleWrites("drawing in RTL");
      await capture(page, "07-drag-fa-rtl-1280");
      assert(relationshipWrites.filter((write) => write.method === "POST").length === rtlPostsBefore + 1, "RTL creation did not send exactly one POST");
      return { relationshipId: created.id, hint: drawn.during.hintText, dir: after.dir, overflow: after.overflow };
    });

    await scenario("11", "en at 1920 keeps the same edge semantics and layout", async () => {
      await setViewport(page, 1920, 1080);
      await setLanguage(page, "en");
      const drawn = await drawRelationship(page, { from: "A190", fromEdge: "start", to: "A210", toEdge: "start" });
      assert(drawn.during.previewType === "SS", `wide preview type is ${drawn.during.previewType}`);
      assert(drawn.during.hintText === "SS — Start to Start", `wide hint text is ${JSON.stringify(drawn.during.hintText)}`);
      const after = await waitForLinks(page, 20, "wide relationship creation");
      const created = after.links.find((link) => link.from === "A190" && link.to === "A210");
      assert(created && created.type === "SS", `wide created link is ${JSON.stringify(created)}`);
      assert(after.dir === "ltr", `document direction is ${after.dir}`);
      assert(after.overflow <= 1, `wide layout overflows by ${after.overflow}px`);
      assertNoScheduleWrites("drawing at 1920");
      await capture(page, "08-drawn-en-1920");
      return { relationshipId: created.id, links: after.count, overflow: after.overflow };
    });

    await scenario("12", "the Edit toolbar dissolves a row that has both halves and the rejoined arrow carries the summed lag", async () => {
      // The leg states its own locale: the reasons the refusals must print and the confirmation's
      // wording are English text, and the served preview opens in the account's language. A leg that
      // borrows another's locale passes or fails on the order the file happens to run in.
      await setLanguage(page, "en");
      // A155 is the row the fixture hands over for this leg: one predecessor and one successor, neither of
      // them an arrow any earlier leg edits, so what its rejoin carries is a fact about the dissolve and
      // about nothing else. TB-FUNC-02 booked Dissolve as PARTIAL partly on the belief that no such row
      // existed here; the fixture says it always did, which is why the leg reads the row rather than the
      // belief.
      const shape = await linkHalves(page, "A155");
      assert(shape.predecessors.length === 1 && shape.successors.length === 1, `A155 is not one predecessor and one successor: ${JSON.stringify(shape)}`);
      const predLink = shape.predecessors[0];
      const succLink = shape.successors[0];
      // 1d and 2d, because the fact under witness is the *sum*. Two zero-lag arrows would let a client
      // that ignores the Calculations box and one that honours it both end at zero and both pass.
      const lagIn = await setRelationshipLag(page, predLink.id, "1");
      const lagOut = await setRelationshipLag(page, succLink.id, "2");

      // The refused half of the same rule, read off the same icon on two rows that carry exactly one
      // half each: A170 is linked only as a successor (A140→A170 seeded at fixtures.py:286-292, plus the
      // A130→A170 scenario 02 draws), A100 only as a predecessor (A100→A110 at :277). Without this, "the
      // icon is live" would only prove the icon is never disabled - which is the decorative control line 5
      // exists to remove - and a reason that names the wrong half would pass unnoticed. A210 is the other
      // terminal row and is deliberately not used for the predecessor read: scenario 11 draws A190→A210,
      // so by the time this leg runs it holds two predecessors and refuses for the *successor* half.
      //
      // These three reads are also the browser's proof of TB-FUNC-02c. Selecting a row does not re-render
      // the workspace; it takes `workspace-view.ts::applyIncrementalWorkspaceUpdate`, which patched the
      // rows and the Add menu and left the rails holding the refusal of the paint before the click. On
      // the head before that repair, every one of the reads below - and the live read after them - printed
      // "select an activity in the grid first" for a row the grid had already selected. A leg that pressed
      // the icon without reading its state would have dissolved the right row and never noticed the icon
      // it arrived through was lying.
      const refused = {};
      for (const [activityId, missing] of [["A170", "successors"], ["A100", "predecessors"]]) {
        const halves = await linkHalves(page, activityId);
        const present = missing === "successors" ? halves.predecessors : halves.successors;
        assert(present.length > 0 && halves[missing].length === 0, `${activityId} is not the one-half row this leg reads: ${JSON.stringify(halves)}`);
        await selectActivity(page, activityId);
        const button = await dissolveButtonState(page);
        assert(button.found, "the Edit toolbar paints no Dissolve icon at all");
        assert(!button.live, `Dissolve is live on ${activityId}, which has no ${missing.slice(0, -1)}: ${JSON.stringify(button)}`);
        assert(new RegExp(`no ${missing.slice(0, -1)}`).test(`${button.reason} ${button.title}`),
          `the refused icon does not name the missing half: ${JSON.stringify(button)}`);
        refused[activityId] = { missing, button };
      }
      await selectActivity(page, "A155");
      const live = await dissolveButtonState(page);
      assert(live.live, `Dissolve stays refused on A155, which has both halves: ${JSON.stringify(live)}`);
      // Not a Dissolve special case: Link is gated on the same selection and reaches the rail through the
      // same repaint, so an icon that lights only for the command under witness is caught here.
      const link = await railButtonState(page, "edit.link");
      assert(link.found, "the Edit toolbar paints no Link icon, so the rail's selection state has nothing else to show");
      assert(link.live, `Link stayed refused on the selected row: ${JSON.stringify(link)}`);

      // Marked through the dialog the Help procedure names, not by writing the register behind the panel's
      // back: the claim being witnessed is that the box the user sees is the box the command reads.
      const preference = await setRetainLagPreference(page, true);
      // OK re-renders the shell. The row the walk selected has to survive that render, because the command
      // dissolves whatever is selected and a lost selection would make the press dissolve nothing - or the
      // wrong thing - while every write assertion below still read as a pass.
      const stillSelected = await selectedActivityId(page);
      assert(stillSelected === "A155", `OK left ${JSON.stringify(stillSelected)} selected, so the press would not run on A155`);
      const beforePress = await linksState(page);

      // Twenty arrows is what scenarios 01-11 leave behind (15 seeded plus the four drawn here less the
      // one scenario 08 deleted, plus the two drawn by 10 and 11). Named before the press so a drift
      // upstream is reported as what it is instead of being absorbed into a wrong post-dissolve count.
      assert(beforePress.count === 20, `the network reaching this leg holds ${beforePress.count} arrows, not the 20 legs 01-11 book: ${JSON.stringify(beforePress.links)}`);

      const writesBefore = dissolveWrites.length;
      await captureConfirmations(page);
      const press = await pressDissolve(page);
      await waitForRowGone(page, "A155", "the press");
      const writes = dissolveWriteBodies(writesBefore);
      assert(writes.length === 1, `the press produced ${writes.length} dissolve documents: ${JSON.stringify(writes)}`);
      const [post] = writes;
      assert(post.method === "POST", `dissolve method ${post.method}`);
      assert(/^\/api\/projects\/preview-rps-01\/p6\/activities\/A155\/dissolve$/.test(post.url), `dissolve path ${post.url}`);
      assert(post.body?.retain_lag === true, `the document the server reads carries retain_lag ${JSON.stringify(post.body?.retain_lag)}`);
      assert(post.body?.contract_version === "p6-activity-dissolve.v1", `contract_version ${JSON.stringify(post.body?.contract_version)}`);
      assert(typeof post.body?.expected_revision === "number" && post.body.expected_revision > 0, `expected_revision ${JSON.stringify(post.body?.expected_revision)}`);

      const confirms = await page.evaluate("window.__dissolveConfirms ?? []");
      assert(confirms.length === 1, `the press raised ${confirms.length} confirmations`);
      assert(/Retain lag is marked on the Calculations tab/.test(confirms[0]), `the confirmation never states the rule it applied: ${JSON.stringify(confirms[0])}`);
      assert(/A145 → A180 \(FS, lag 3d\)/.test(confirms[0]), `the confirmation does not preview the summed rejoin: ${JSON.stringify(confirms[0])}`);

      const after = await waitForLinks(page, beforePress.count - 1, "the network after dissolving A155");
      const strays = after.links.filter((link) => link.from === "A155" || link.to === "A155");
      assert(strays.length === 0, `arrows still touch the dissolved row: ${JSON.stringify(strays)}`);
      const rejoined = after.links.find((link) => link.from === "A145" && link.to === "A180");
      assert(rejoined && rejoined.type === "FS", `the rejoin is ${JSON.stringify(rejoined)}`);
      const badge = after.lagBadges.find((entry) => entry.relationshipId === rejoined.id);
      assert(badge?.text === "+3d", `the rejoined arrow carries ${JSON.stringify(badge)} rather than the 1d + 2d sum`);
      await capture(page, "09-dissolve-rejoin-summed-lag-en-1920");

      await page.reload();
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after the dissolve");
      await sleep(1500);
      const reloaded = await waitForLinks(page, beforePress.count - 1, "the rejoin after a full reload");
      const persisted = reloaded.links.find((link) => link.from === "A145" && link.to === "A180");
      assert(persisted && persisted.type === "FS", `the rejoin did not survive the reload: ${JSON.stringify(persisted)}`);
      const persistedBadge = reloaded.lagBadges.find((entry) => entry.relationshipId === persisted.id);
      assert(persistedBadge?.text === "+3d", `the summed lag did not survive the reload: ${JSON.stringify(persistedBadge)}`);
      const gone = await page.evaluate(`!document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A155"]')`);
      assert(gone, "the dissolved activity came back after a reload");
      await capture(page, "10-dissolve-persisted-en-1920");
      return {
        chain: { predecessor: predLink.id, successor: succLink.id, badges: [lagIn, lagOut] },
        press,
        refusedOn: refused,
        rail: { dissolve: live, link },
        preference: { legend: preference.panel.legend, boxes: preference.panel.boxes, key: preference.register.key },
        post: { url: post.url, body: post.body },
        confirm: confirms[0],
        rejoin: { relationshipId: rejoined.id, type: rejoined.type, lag: badge.text },
        links: reloaded.count,
      };
    });

    await scenario("13", "with Retain lag unmarked a row with two predecessors and two successors rejoins every neighbour at zero lag", async () => {
      await setLanguage(page, "en");
      // The control leg, on the harder row. Help's own default is that "any lag applied to relationships
      // with the dissolved activity is removed" (pages.txt:11328-11331), and a box that can be marked but
      // not cleared is not a preference. A190 goes into this leg with two arrows on each side - A180→A190
      // and A190→A200 as seeded (src/construction_pm/preview/fixtures.py:297, :298), plus A150→A190 and
      // A190→A210 drawn by scenarios 10 and 11 - so the service has to rejoin two predecessors to two
      // successors, four created arrows, every one of them at zero. The lag inputs are again 1d and 2d so
      // the only difference between this leg and scenario 12 is the checkbox.
      const shape = await linkHalves(page, "A190");
      assert(shape.predecessors.length === 2 && shape.successors.length === 2, `A190 is not the two-by-two row legs 10 and 11 built: ${JSON.stringify(shape)}`);
      const predLink = shape.predecessors.find((link) => link.other === "A180");
      const succLink = shape.successors.find((link) => link.other === "A200");
      assert(predLink && succLink, `A190 no longer holds its seeded arrows: ${JSON.stringify(shape)}`);
      const lagIn = await setRelationshipLag(page, predLink.id, "1");
      const lagOut = await setRelationshipLag(page, succLink.id, "2");
      const preference = await setRetainLagPreference(page, false);
      await selectActivity(page, "A190");
      // Two writes sit between the row click that used to eat the selection. The lag writes reload the
      // project, and that reload carried the WBS node and the view criteria across while dropping the
      // selected activity (`main.ts::carryActivitySelection`); the preferences dialog then writes the
      // layout, and `main.ts::commitLayout` painted its success from the pre-await snapshot, so a row
      // clicked during that POST was painted back to unselected. A row that is not selected at this
      // point makes the refused icon below correct, so the leg names the selection it lost instead of
      // letting the toolbar take the blame for the state underneath it.
      const selectedRow = await selectedActivityId(page);
      assert(selectedRow === "A190", `the lag writes and the preferences dialog left ${JSON.stringify(selectedRow)} selected, so this press would not run on A190`);
      const beforePress = await linksState(page);
      assert(beforePress.count === 19, `the network reaching this leg holds ${beforePress.count} arrows, not the 19 scenario 12 left: ${JSON.stringify(beforePress.links)}`);

      const writesBefore = dissolveWrites.length;
      await captureConfirmations(page);
      const press = await pressDissolve(page);
      await waitForRowGone(page, "A190", "the unmarked press");
      const writes = dissolveWriteBodies(writesBefore);
      assert(writes.length === 1 && writes[0].body?.retain_lag === false, `the document the server reads is ${JSON.stringify(writes)}`);
      const confirms = await page.evaluate("window.__dissolveConfirms ?? []");
      assert(confirms.length === 1, `the press raised ${confirms.length} confirmations`);
      assert(!/Retain lag/.test(confirms[0]), `the unmarked press still claims the preference applies: ${JSON.stringify(confirms[0])}`);
      assert(!/lag [1-9]/.test(confirms[0]), `the preview promises a lag the write will not carry: ${JSON.stringify(confirms[0])}`);

      // Four arrows in, four out: the count does not move while the network changes completely, so the
      // count alone cannot be the claim and the arrow set is asserted instead.
      const after = await waitForLinks(page, beforePress.count, "the network after dissolving A190");
      const strays = after.links.filter((link) => link.from === "A190" || link.to === "A190");
      assert(strays.length === 0, `arrows still touch the dissolved row: ${JSON.stringify(strays)}`);
      const rejoins = after.links.filter((link) => ["A180", "A150"].includes(link.from) && ["A200", "A210"].includes(link.to));
      assert(rejoins.length === 4, `the two-by-two rejoin made ${rejoins.length} arrows, not four: ${JSON.stringify(rejoins)}`);
      const badged = rejoins.filter((link) => after.lagBadges.some((badge) => badge.relationshipId === link.id));
      assert(badged.length === 0, `the unmarked dissolve painted a lag badge on ${JSON.stringify(badged)}`);
      // No badge is also what a lag the client forgot to draw would look like, so ask the stored row: the
      // editor the arrow menu opens is filled from the relationship the server holds.
      const stored = await relationshipLagValue(page, rejoins.find((link) => link.from === "A180" && link.to === "A200").id);
      assert(stored && stored.number === 0, `the rejoined row holds ${JSON.stringify(stored)}, not zero lag`);

      await page.reload();
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after the unmarked dissolve");
      await sleep(1500);
      const reloaded = await waitForLinks(page, beforePress.count, "the zero-lag rejoins after a full reload");
      assert(!reloaded.links.some((link) => link.from === "A190" || link.to === "A190"), "an arrow returned to the dissolved A190");
      const persisted = reloaded.links.filter((link) => ["A180", "A150"].includes(link.from) && ["A200", "A210"].includes(link.to));
      assert(persisted.length === 4, `only ${persisted.length} of the four rejoins survived the reload: ${JSON.stringify(persisted)}`);
      assert(!reloaded.lagBadges.some((badge) => rejoins.some((link) => link.id === badge.relationshipId)), "a zero-lag rejoin grew a lag badge after the reload");
      const gone = await page.evaluate(`!document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A190"]')`);
      assert(gone, "the dissolved activity A190 came back after a reload");
      await capture(page, "11-dissolve-unmarked-zero-lag-en-1920");
      return {
        chain: { predecessor: predLink.id, successor: succLink.id, badges: [lagIn, lagOut] },
        press,
        preference: { retainLag: preference.register.calculations.retainLag, key: preference.register.key },
        confirm: confirms[0],
        rejoins: persisted.map((link) => ({ relationshipId: link.id, from: link.from, to: link.to, type: link.type })),
        storedLag: stored,
        links: reloaded.count,
      };
    });

    assert(exceptions.length === 0, `runtime exceptions: ${exceptions.join(" | ")}`);
    assert(consoleErrors.length === 0, `console errors: ${consoleErrors.join(" | ")}`);
    assert(apiFailures.length === 0, `API 5xx: ${JSON.stringify(apiFailures)}`);
  } finally {
    // The preview is this harness's own process and temp database, and CI will not clean them up.
    // Released before the stamp and the write, so a hung server cannot hold the job open.
    if (witness) await witness.stop();
    writeReport();
    await chrome.stop();
  }
}

main().then(() => {
  log(`\n${scenarios.filter((entry) => entry.status === "pass").length}/${scenarios.length} scenarios passed`);
  process.exitCode = 0;
}).catch((error) => {
  log(`\nFAILED: ${error && error.stack ? error.stack : error}`);
  process.exitCode = 1;
});
