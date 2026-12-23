/**
 * Line 1, ADM-004n - the organization's row of the Admin Preferences dialog, witnessed in a served browser:
 * the tab paints a row nobody has written, a privilege holder writes it, a project with no row of its own
 * starts answering it, a project that has one keeps it, a second administrator's write conflicts the dialog,
 * and a user without the edit privilege reads the same row the editor wrote and is refused on the write.
 *
 * What Help says, and where the corpus proves it (docs/reference/help, footer-named pages):
 *   G57535-02 ch. 12 printed p. 3 of 49, reprinted as G57530-01 §4 administration chunk 36 (its own footer
 *   "Page 1 of 7"): "Your organization can define a series of application-wide parameters and values that
 *   apply to all projects." The sentence beside it is what makes this page identifiable, and it is the page's
 *   second half: "While all users can view these settings, a user must have special security privileges to
 *   edit them." The next paragraph names the writer: "Application administrators use the Admin Preferences
 *   dialog box to establish default settings. You can use this dialog box to check the defaults that have
 *   been defined."
 *   So the printed model has two tiers and one dialog: the organization's numbers, and any project's view of
 *   them. Scenarios 01-04 measure both tiers in the same window; scenario 06 measures the view/edit split on
 *   the served routes rather than claiming it from the prose.
 *
 * What this harness measures, as opposed to what the unit's own tests measure:
 * `tests/test_admin_application_preferences_v26.py` walks the reserved route in-process, and the 207 legs of
 * `apps/web/src/workspace-administration.test.ts` drive the dialog against a fake host. Neither proves that
 * the built bundle paints the organization's row on its own tab, that the Save on that tab travels the
 * reserved path with the payload the *real* route accepts, or that the resolver changes a project's numbers
 * after that write. The last two are not theoretical: a fake transport echoes the body it is handed, so the
 * client legs accepted a `view_currency` key that the reserved route refuses by name - the served walk is
 * what found it (see "Measured facts" below).
 *
 * Measured facts this harness depends on (read or probed on the tree it runs on):
 *   - a fresh preview seeds no preferences row at all: `open_preview_runtime` runs only
 *     `administration.initialize()`, so GET on the reserved key answers `scope: "defaults"` at revision 0,
 *     and GET on the project key answers the same tier (`view_currency_probe.py` in docs/workspace/evidence/adm004n-app-wide-window-2026-12-23, 2026-12-23).
 *   - the reserved route refuses `view_currency` and accepts every other dialog key: the dialog's own body
 *     shape answered 400 ADMIN_APPLICATION_VIEW_CURRENCY_UNSUPPORTED, the same body without that key answered
 *     200 and moved the row 0 -> 1, and the project route accepted the identical body at 200. The client
 *     therefore drops that one key from the organization's write (`saveApplicationPreferences`), and the
 *     asymmetry is pinned by a leg, not assumed.
 *   - the tier is the server's answer, never a client guess: `_preferences_dto(..., scope=...)`
 *     (src/construction_pm/administration_api.py:120-132) and `resolve_preferences`
 *     (src/construction_pm/administration_scope.py:59-86) decide by *presence* - own row, else application row,
 *     else shipped defaults - so a row that stores the defaults still answers `project`.
 *   - after the application row exists, a project with no row of its own answers `scope: "application"` while
 *     its own `revision` stays where it is: `AdministrationService.preferences` keeps the project's guard and
 *     names the tier the values came from (src/construction_pm/administration_application.py:246-253),
 *     because the write that follows is guarded on the row the project owns. Scenario 03 reads both halves off
 *     the painted dialog.
 *   - viewing is open and editing is not, and the two gates are different: the shell hides the Administration
 *     menu on `canAdministerProject(roles)` (apps/web/src/workspace-desktop-shell.ts:2012-2016), while the
 *     route spends `global.edit_admin_preferences`
 *     (src/construction_pm/administration_api.py:96, enforced at :2041-2070). Measured over the six preview
 *     personas (`persona_probe.py` in docs/workspace/evidence/adm004n-app-wide-window-2026-12-23): `viewer` gets menu=false, read=200 with a tier, and
 *     write=403 ADMIN_PERMISSION_DENIED - the only combination that shows both printed halves in one session.
 *   - saving either row runs `onPreferencesSaved`, which re-renders the workspace and remounts this window
 *     (apps/web/src/main.ts:8204-8251) with the tab the administrator was on handed back as `initialTab`, if
 *     that tab is in `ADMIN_TAB_KEYS` (:875). The carried tab is therefore observable, and a key missing from
 *     that set shows up here as the dialog falling back to Preferences after its own Save.
 *   - a preferences write repaints TWICE: the same save queues `loadActiveActivityDurationDefault`
 *     (main.ts:8621) and `loadActiveOnlineHelpPreference` (:8695), and each one goes through
 *     `renderAppPreservingDrafts` (:2535), which rebuilds the window node (workspace-view.ts:5763) while the
 *     mount spends `pendingAdminTab` and clears it (:8268). Which tab a repaint carries is therefore a DOM fact with
 *     a DOM check, and scenario 02 asserts the whole observed sequence rather than only the end state: every window
 *     the save mounted has to name the organization's tab (:793), and the tally of tab-carrying nodes has to cover
 *     the marks that sequence collapses (:791), because a final-state read cannot tell a repaint that dropped the tab
 *     from a rebuild that never carried it. The answer the tree carries is now one carrier:
 *     `renderAppPreservingDrafts` asks `preserveAdminTabAcrossRender` (:2558, landed on main by #2748 for the
 *     same shape found on the Industry tab), which re-reads the open tab on every repaint and remembers it
 *     across the gap where nothing is painted. ADM-004n's own half of that seam is `ADMIN_TAB_KEYS` (:875)
 *     learning `application-preferences`, without which the carrier refuses this tab.
 *   - what the walk can see is the window node's own `data-admin-tab` (workspace-administration.ts:7471), mirrored by
 *     `render()` before its loading branch. The body carries `data-admin-active-tab` only once administration has
 *     answered, and during the remount there is no `.cp-admin-body` in the document to read a tab off.
 *   - the mark the observer files for a window node whose own `data-admin-tab` is unset is the literal
 *     `window-without-tab`, built in the same expression that prefixes the host marks - which is why the sample is
 *     taken off the node that exists in every state: module memory is not a DOM fact, and a witness cannot read it.
 *   - run 25 reddened this harness and not the product: the read taken right after `saveAdminForm`
 *     returned found no form at all (`app=false project=false`) on the assertion run 24 had passed, because
 *     the second of the two background reads above can resolve after the five quiet samples the settle loop
 *     measures - the window is then in the loading branch (:7472), where no `[data-admin-body]` exists,
 *     while the observer's marks for the same save still name the organization's tab on every paint. Every
 *     post-interaction read now goes through `readSettledPaint`, which waits for *either* form before
 *     reading the same `paintedState`, and the reads that had to wait are counted in the report as
 *     `paintGapReads` so the gap stays a measurement rather than becoming something the instrument hides. Runs 26,
 *     27, 29 and 31 each needed the settled read once and runs 28 and 30 not at all, and the booked run's own count
 *     is the artifact's `paintGapReads` printed beside those transcripts - the Actions lane's own witness of this
 *     harness printed its count beside them, and it is not the booked one - every one of them is in this unit's
 *     evidence bundle, so the census is repeatable - which is the shape of an intermittent repaint rather than a
 *     fixed sequence: the walk asserts the tab the product carries, not the timing of its reads. The reruns made a
 *     second blindness visible in the marks themselves. They collapse consecutive identical values, which is right
 *     for "which tabs did the window hold, in order" and blind for "how many paints said so": a save that never
 *     remounted the window and one that remounted it twice and carried the tab both times print the same sequence. So
 *     the observer reports the tally of tab-carrying nodes it saw added (`paintedPaints`, emitted as
 *     `paintsAfterSave` and asserted against the length of the sequence it collapses at :791) beside the sequence.
 *     Which pair a run recorded is left to the artifact, and `read_marks.py` in the evidence directory prints it out
 *     of there into `marks-census.log`: the tally is the measurement, the collapsed sequence is its shadow, and
 *     neither belongs in a comment that has to outlive the run which wrote it.
 *   - arriving on the organization's tab reads its row (`ensureApplicationPreferences`,
 *     workspace-administration.ts:7548), and so does the Save's own re-read. Scenario 05 therefore opens the
 *     tab *before* the out-of-band write and asserts the painted guard equals the revision that write spends;
 *     the order the other way round produced a clean save instead of the conflict, because the dialog had
 *     simply read the row after it moved.
 *   - switching persona needs the session spent first: `/preview/login` answers a signed-in browser with the
 *     "You are signed in" card and no persona forms (src/construction_pm/preview/server.py:845-851), so
 *     scenario 06 POSTs `/preview/logout` and reloads, the sequence activity-udf-values-v26.mjs:96-104 uses.
 *   - the booked green walk is `witness_ci51328166350.log` in
 *     `docs/workspace/evidence/adm004n-app-wide-window-2026-12-23`, beside its artifact `witness_ci51328166350.json`
 *     (the lane runs `npm run build` before the harness because `witness-boot.mjs` does not build, so the report's
 *     gitHead and testedCodeSha are the same commit). The served walk this unit found its three defects on ships
 *     beside it as `witness_final.log` with `witness_final.json`, counted among the earlier passes rather than as the
 *     booking. Neither the head sha nor the run's own tallies are copied into this comment: the sha is the first
 *     field of that artifact and the tallies are printed into it by the pass, so quoting either here would give a
 *     moving fact a second home that no gate keeps honest
 *   - what the scenarios assert, and therefore what a rerun cannot move: the reserved route answers the first read
 *     with no row (:694), exactly one organization tab is offered (:707) and it paints its own form and not the
 *     project's (:712, :716), the fiscal month offers twelve options and the currency box takes three characters
 *     (:745, :747), the organization's Save spends exactly one reserved PUT and never reaches the project route
 *     (:809, :811), the project's Save spends its own single write and leaves the organization's count where it was
 *     (:910, :912), one stale Save reaches the wire as exactly one 409 and the conflict scenario spends three writes
 *     on the reserved path (:980, :1100), a viewer sees neither the Administration trigger nor the command and its
 *     write is refused with the row left where it was (:1080, :1089, :1093), five PUTs cross the reserved path in all
 *     (:1098), and the run records no page exception and no console error (:1109, :1110).
 *   - what a rerun is free to change stays in the artifact and is read back from it: the head sha, the tab and key
 *     counts of the first paint, `paintsAfterSave` and `bodiesAfterSave`, `paintGapReads`, the per-path wire census
 *     and `noiseAttribution` are all printed into `witness.json`, and `read_marks.py` beside it prints the pair the
 *     two repaint instruments were written to separate, into `marks-census.log`. This header once named two of those
 *     pairs; a later pass moved both on byte-identical product - the bundle carries a served-browser witness of this
 *     harness on one product recording one pair and another recording another, which is the defect this rule exists
 *     to close.
 *
 * Run: cd apps/web && CUBI_CHROME_NO_SANDBOX=1 PYTHONPATH=../../src node e2e/adm004n-application-wide-prefs-v26.mjs
 *      (or CUBI_PREVIEW_URL=http://127.0.0.1:4193 to attach to an already-served preview)
 *
 * Output: e2e/artifacts/adm004n-application-wide-prefs-v26/witness.json (gitignored) plus frames.
 * Nothing from the run is committed - the probe is the artifact, per the owner's 2026-12-18 directive.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  pinWorkspaceLanguage,
  waitForHttp,
} from "./preview-e2e.mjs";
import {
  attributeWitnessNoise,
  ensurePreview,
  stampWitnessReport,
} from "./witness-boot.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const PROJECT = "preview-rps-01";
const APP_PATH = `/api/projects/${PROJECT}/administration/application-preferences`;
const PREFS_PATH = `/api/projects/${PROJECT}/administration/preferences`;
const APP_FORM = "[data-administration-page] [data-admin-application-preferences-form]";
const PROJECT_FORM = "[data-administration-page] [data-admin-preferences-form]";
// The artifact directory is the harness stem: .github/workflows/line5-browser-witness.yml:291-305
// derives the verdict target as "apps/web/e2e/artifacts/$base" with base = the file name minus .mjs.
const STEM = "adm004n-application-wide-prefs-v26";
const outDir = join(artifactsDir, STEM);
const reportDir = join(tmpdir(), STEM);
mkdirSync(outDir, { recursive: true });
mkdirSync(reportDir, { recursive: true });

/**
 * Seven of the dialog's eight General settings, as the dialog names them and as the DTO answers them. The
 * eighth is the default activity duration, compared apart from this list because it paints a number and a
 * unit; ch. 12 printed p. 5 of 49 names that one here beside the code separator and the starting day of week,
 * and the five above them in this list are settings the dialog carried before this tab existed.
 *
 * The control name is `admin-` plus the prefix the shared renderer was given - `""` on the project's tab,
 * `"app-"` on the organization's - and the row key is the column. The pair is what lets one comparison judge
 * both paints: the numbers on the screen have to be the numbers the route answered, whichever row answered them.
 */
const GENERAL_CONTROLS = [
  ["currency", "currency"],
  ["unit", "unit_of_measure"],
  ["date-display", "date_display"],
  ["decimals", "decimal_places"],
  ["fiscal-month", "fiscal_year_start_month"],
  ["code-separator", "code_separator"],
  ["week-start", "week_start_day"],
];
const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06"];

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const appWrites = [];
const appReads = [];
const projectWrites = [];
const projectReads = [];
const otherWrites = [];
const sessionWrites = [];
const scenarios = [];
const screenshots = [];

/** Which scenario a captured line of noise belongs to, for the attribution pass at the end. */
let active = null;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, at: new Date().toISOString(), ...details, status });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  active = id;
  log(`\n[${id}] ${name}`);
  const details = (await body()) ?? {};
  active = null;
  record(id, name, "pass", details);
  return details;
}

async function capture(page, name) {
  const file = `${STEM}/${name}.png`;
  await page.screenshot(file);
  screenshots.push(file);
}

async function openAdministration(page) {
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="administration"]');
    if (!trigger) return { found: false };
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return { found: true };
  })()`);
  assert(opened.found, "the administration menu is missing from the served shell");
  await sleep(300);
  let clicked = false;
  for (let attempt = 0; attempt < 12 && !clicked; attempt += 1) {
    clicked = await page.evaluate(`(() => {
      const item = document.querySelector('[data-desktop-command="admin.preferences"]');
      if (!item || item.disabled || !item.getClientRects().length) return false;
      item.click();
      return true;
    })()`);
    if (!clicked) await sleep(200);
  }
  assert(clicked, "Administration > Admin Preferences is missing, hidden or disabled");
  await page.waitFor(
    `Boolean(document.querySelector("[data-administration-page] [data-admin-tab]"))`,
    "administration tabs",
    90000,
  );
  await sleep(500);
}

async function openAdminTab(page, key) {
  await page.click(`[data-administration-page] [data-admin-tab="${key}"]`);
  await page.waitFor(
    `document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab === ${JSON.stringify(key)}`,
    `administration ${key} tab`,
    30000,
  );
  if (key === "application-preferences") {
    // The tab reads its row when it is clicked (`workspace-administration.ts:7548`), so between the click and
    // the answer it paints a status panel instead of a form. A fixed sleep reads that as a missing form, which
    // is what the first local run of this harness did; waiting for one of the two painted outcomes does not.
    await page.waitFor(
      `Boolean(document.querySelector("[data-administration-page] [data-admin-application-preferences-form]"))` +
      ` || Boolean(document.querySelector("[data-administration-page] [data-admin-application-error]"))`,
      "the organization's tab painting either its form or its refusal",
      30000,
    );
  }
  await sleep(400);
}

/**
 * One read of both preferences forms, taken from the live nodes only.
 *
 * The harness never guesses which form it is looking at: it reads both markers, so a tab that painted the
 * wrong row - or painted the right row under the other form's marker - is visible as a shape mismatch rather
 * than as a number that happens to look plausible.
 */
const paintedState = `(() => {
  const host = document.querySelector("[data-administration-page]");
  const body = host?.querySelector("[data-admin-body]");
  const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
  const controls = (node) => node ? [...node.querySelectorAll("[name]")].map((f) => ({
    name: f.name,
    value: f.value,
    disabled: f.disabled,
    maxlength: f.getAttribute("maxlength"),
    options: f.tagName === "SELECT" ? [...f.options].map((o) => o.value) : null,
  })) : null;
  const app = host?.querySelector("[data-admin-application-preferences-form]");
  const project = host?.querySelector("[data-admin-preferences-form]");
  return {
    activeTab: body?.dataset.adminActiveTab ?? null,
    mounted: host?.dataset.administrationMounted ?? null,
    appForm: Boolean(app),
    projectForm: Boolean(project),
    appControls: controls(app),
    projectControls: controls(project),
    appSave: text(app?.querySelector('button[type="submit"]')),
    projectSave: text(project?.querySelector('button[type="submit"]')),
    appMeta: text(host?.querySelector("[data-admin-application-preferences-meta]")),
    projectMeta: text(host?.querySelector("[data-admin-preferences-meta]")),
    appScope: text(host?.querySelector("[data-admin-application-scope]")),
    appHint: text(host?.querySelector("[data-admin-application-hint]")),
    appError: text(host?.querySelector("[data-admin-application-error]")),
    appPainting: text(body?.querySelector(".cp-calendar-empty")),
    projectScope: text(host?.querySelector("[data-admin-preferences-scope]")),
    retry: Boolean(host?.querySelector('[data-admin-action="reload-application-preferences"]')),
    notice: text(host?.querySelector("[data-admin-notice]")),
    tabButtons: [...(host?.querySelectorAll("[data-admin-tab]") ?? [])].map((b) => ({
      key: b.dataset.adminTab,
      label: text(b),
    })),
  };
})()`;

/** True once the window is showing a preferences form rather than a repaint's loading panel. */
const FORM_PAINTED = `Boolean(document.querySelector("[data-administration-page] [data-admin-application-preferences-form]"))`
  + ` || Boolean(document.querySelector("[data-administration-page] [data-admin-preferences-form]"))`;

/** Reads that found the window mid-repaint and had to wait for it to land. Reported, not swallowed. */
let gapReads = 0;

/**
 * `paintedState` taken once the window has a form on screen, with the waits counted.
 *
 * Found on run 25, not on run 24: the read immediately after `saveAdminForm` answered `app=false
 * project=false`, because a preferences write queues two background reads (main.ts:8248, :8262), each one
 * repaints through `renderAppPreservingDrafts` (:2535), and the second can resolve after the five quiet
 * samples the settle loop measures. In that instant the window is in its loading branch
 * (workspace-administration.ts:7472) and no `[data-admin-body]` exists to hold a form. The observer's marks
 * for the same save still show the tab on every paint, so the gap is the sampler's problem and not the
 * product's. A read that finds nothing therefore waits for either form and reads again; a read that finds
 * the window never painting one hands the empty state back so the scenario's own assertion still says what
 * is missing, with its own dump.
 */
async function readSettledPaint(page, label) {
  const state = await page.evaluate(paintedState);
  if (state.appForm || state.projectForm) return state;
  gapReads += 1;
  const landed = await page
    .waitFor(FORM_PAINTED, `${label} painting one of its forms after its repaint`, 20000)
    .then(() => true, () => false);
  return landed ? page.evaluate(paintedState) : state;
}

/** A row read over the page's own session, in the DTO's own names. */
async function readRow(page, path) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path.slice(1))}, { credentials: "same-origin" });
    const text = await response.text();
    let body = null;
    try { body = JSON.parse(text); } catch { body = null; }
    return {
      status: response.status,
      code: body?.code ?? null,
      scope: body?.scope ?? null,
      revision: body?.revision ?? null,
      updatedBy: body?.updated_by ?? null,
      currency: body?.currency ?? null,
      unit_of_measure: body?.unit_of_measure ?? null,
      date_display: body?.date_display ?? null,
      decimal_places: body?.decimal_places ?? null,
      fiscal_year_start_month: body?.fiscal_year_start_month ?? null,
      code_separator: body?.code_separator ?? null,
      week_start_day: body?.week_start_day ?? null,
      default_activity_duration: body?.default_activity_duration ?? null,
      keyCount: body ? Object.keys(body).length : 0,
    };
  })()`, { awaitPromise: true });
}

/**
 * A write the dialog cannot make on its own: the reserved route, one named field, a guard supplied by caller.
 *
 * Scenario 05 needs a second administrator to move the row while the dialog holds its copy, and the only way
 * to make that happen in one browser session is to ask the route directly. Naming one field is legal here -
 * `application_record_from_changes` merges over the stored application row, not over the defaults, which is
 * what keeps a one-field patch from resetting the tab.
 */
async function applicationPut(page, changes, expectedRevision) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(APP_PATH.slice(1))}, {
      method: "PUT",
      credentials: "same-origin",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(${JSON.stringify({ ...changes, expected_revision: expectedRevision })}),
    });
    const text = await response.text();
    let body = null;
    try { body = JSON.parse(text); } catch { body = null; }
    return {
      status: response.status,
      code: body?.code ?? null,
      scope: body?.scope ?? null,
      revision: body?.revision ?? null,
      decimal_places: body?.decimal_places ?? null,
      fiscal_year_start_month: body?.fiscal_year_start_month ?? null,
      details: body?.details ?? null,
      keys: body ? Object.keys(body).slice(0, 8) : [],
    };
  })()`, { awaitPromise: true });
}

/**
 * Submit whichever preferences form is showing and return the notices the dialog painted.
 *
 * Measured on this family (ADM-004d, re-used by ADM-004l; the transcript that first run filed was a scratch file and is not in the tree, so the shape is re-measured by the tally this harness files, which `read_marks.py` in the evidence directory prints out of the artifact): a successful save runs
 * `onPreferencesSaved`, which rebuilds the window, so the confirmation line exists only in the nodes the
 * observer saw. Waiting on the node after the submit races the remount and loses.
 */
async function saveAdminForm(page, selector) {
  const armed = await page.evaluate(`(() => {
    if (!document.querySelector("[data-administration-page]")) return false;
    window.__awnObserver?.disconnect();
    window.__awnNotices = [];
    // Every tab the window held after this point, in order, read off the mutation records rather than sampled.
    // The tab the save leaves behind is the claim scenario 02 makes, and a sampler cannot see a window that is
    // mounted and replaced between two reads: the first local run reported "preferences" with no evidence of
    // whether the carried tab had ever been painted at all. Both marks are recorded because the two attributes
    // are not painted at the same moments - the body's data-admin-active-tab (:7521) exists only once
    // administration has answered, the window node's data-admin-tab (:7471) exists in every
    // state - and the gap between them is exactly where the carry has to hold.
    window.__awnBodies = [];
    // The sequence above collapses repeats on purpose; this tally does not, because a repaint that
    // re-adds a body under the same tab is invisible in the sequence and is exactly the paint the
    // claim "the tab held through every mount" has to count.
    window.__awnPaints = 0;
    const read = (records) => {
      const node = document.querySelector("[data-administration-page] [data-admin-notice]");
      const text = (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
      if (text && window.__awnNotices[window.__awnNotices.length - 1] !== text) window.__awnNotices.push(text);
      if (!records) return;
      for (const record of records) {
        for (const added of record.addedNodes) {
          if (added.nodeType !== 1) continue;
          const windows = added.matches?.("[data-administration-page]")
            ? [added, ...added.querySelectorAll("[data-administration-page]")]
            : [...added.querySelectorAll?.("[data-administration-page]") ?? []];
          const bodies = added.matches?.("[data-admin-body]")
            ? [added, ...added.querySelectorAll("[data-admin-body]")]
            : [...added.querySelectorAll?.("[data-admin-body]") ?? []];
          const marks = [
            // Plain concatenation: a nested template literal would close the string this whole script is
            // carried in, and node --check is the only thing that says so.
            ...windows.map((w) => "host:" + (w.dataset.adminTab ?? "window-without-tab")),
            ...bodies.map((b) => "body:" + (b.dataset.adminActiveTab ?? "body-without-tab")),
          ];
          window.__awnPaints += marks.length;
          for (const mark of marks) {
            if (window.__awnBodies[window.__awnBodies.length - 1] !== mark) window.__awnBodies.push(mark);
          }
        }
      }
    };
    read();
    window.__awnObserver = new MutationObserver(read);
    window.__awnObserver.observe(document.body, { childList: true, subtree: true });
    return true;
  })()`);
  assert(armed, "the Administration window is missing");
  const submitted = await page.evaluate(`(() => {
    const form = document.querySelector(${JSON.stringify(selector)});
    if (!form) return false;
    form.requestSubmit();
    return true;
  })()`);
  assert(submitted, `the shown tab's preferences form is missing: ${selector}`);
  // One sampling loop from the moment of the submit, because the interesting sequence lives in the rebuild the
  // save causes and a harness that waits for the notice first is already looking at the wreckage. What it
  // measures: the remount runs a fresh administration read, and while that is in flight the window paints its
  // loading panel with no `[data-admin-body]` at all (`workspace-administration.ts:7472`), so a fixed sleep can
  // sample the absence and report it as the tab being lost. Nothing here waits for a particular tab value, so
  // the tab-carry claim in scenario 02 stays falsifiable, and the marks record every tab the window held
  // between the submit and the quiet - which distinguishes "the rebuild never reopened the tab" from "the
  // rebuild reopened it and a later repaint dropped it".
  let settled = null;
  let stable = 0;
  const history = [];
  const quiet = Date.now() + 45000;
  while (Date.now() < quiet && !(stable >= 5 && /saved|not saved/i.test(settled?.notices?.join(" | ") ?? ""))) {
    const sample = await page.evaluate(`(() => {
      const host = document.querySelector('[data-administration-page]');
      const body = host?.querySelector('[data-admin-body]');
      const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
      return {
        present: Boolean(body),
        tab: body?.dataset.adminActiveTab ?? null,
        form: Boolean(body?.querySelector(${JSON.stringify(selector)})),
        notices: window.__awnNotices ?? [],
        bodies: window.__awnBodies ?? [],
        paints: window.__awnPaints ?? 0,
        error: text(host?.querySelector('[data-admin-application-error]')),
        painting: text(body?.querySelector('.cp-calendar-empty')),
        paintedMeta: text(host?.querySelector('[data-admin-application-preferences-meta]')),
        projectMeta: text(host?.querySelector('[data-admin-preferences-meta]')),
      };
    })()`);
    stable = sample.present && sample.form && settled?.tab === sample.tab ? stable + 1 : 0;
    const mark = `${sample.present ? sample.tab ?? "window-without-tab" : "no-window"}/${sample.form ? "form" : "blank"}`;
    if (history[history.length - 1] !== mark) history.push(mark);
    settled = sample;
    await sleep(120);
  }
  const observed = JSON.stringify({
    ...settled, notices: settled?.notices?.slice(-2) ?? [], history,
  }).slice(0, 900);
  assert(/saved|not saved/i.test(settled?.notices?.join(" | ") ?? ""),
    `the save left no confirmation on the window: ${observed}`);
  assert(settled?.present, `the Administration window never came back after the save: ${observed}`);
  assert(settled.form, `the shown tab never repainted its form: ${selector} - ${observed}`);
  await page.evaluate(`(() => { window.__awnObserver?.disconnect(); return true; })()`);
  return {
    notices: settled.notices,
    activeTab: settled.tab,
    paintedPaints: settled.paints,
    paintedBodies: settled.bodies,
    tabHistory: history,
    paintedMeta: settled.paintedMeta,
    projectMeta: settled.projectMeta,
  };
}

/**
 * The painted revision guard, in the shape the tab's own tail renders it.
 *
 * `applicationFormTail` (workspace-administration.ts:6431-6436) prints `Revision N` and appends
 * ` · updated_by` once the row carries an author, so a whole-string equality on the guard breaks the moment
 * the row has been written - which the first local run of this harness discovered on the organization's tab
 * ("Revision 1 · preview-admin" against an expected "Revision 1"). The number is the claim: it is what the
 * next Save sends as `expected_revision`, and a dialog holding a stale one is the failure this witness exists
 * to catch. The author is asserted separately, only where the scenario knows who wrote the row.
 */
function guardProblems(meta, revision, author) {
  const problems = [];
  if (!meta.startsWith(`Revision ${revision}`)) problems.push(`expected revision ${revision}, painted "${meta}"`);
  if (author && !meta.includes(`· ${author}`)) problems.push(`the guard does not name ${author}: "${meta}"`);
  return problems;
}

/**
 * The eight General settings as painted - nine inputs - compared to the row that answered.
 *
 * One function for both tabs, because the dialog shows the same eight settings on each and CUBI renders
 * them from one shared function; the prefix is the only thing the two rows differ by in the markup.
 */
function paintProblems(controls, prefix, row) {
  const problems = [];
  if (!controls) return [`no form painted for the ${prefix || "project"} row`];
  for (const [suffix, key] of GENERAL_CONTROLS) {
    const name = `admin-${prefix}${suffix}`;
    const field = controls.find((f) => f.name === name);
    if (!field) {
      problems.push(`${name} is not painted`);
      continue;
    }
    const stored = row[key];
    const wanted = stored === null || stored === undefined ? "" : String(stored);
    if (field.value !== wanted) {
      problems.push(`${name} paints ${JSON.stringify(field.value)}, the row answers ${JSON.stringify(wanted)}`);
    }
  }
  const count = controls.find((f) => f.name === `admin-${prefix}activity-duration`);
  const unit = controls.find((f) => f.name === `admin-${prefix}activity-duration-unit`);
  const storedDuration = String(row.default_activity_duration ?? "");
  const paintedDuration = `${count?.value ?? ""}${unit?.value ?? ""}`;
  if (!count || !unit) {
    problems.push(`admin-${prefix}activity-duration is not painted as the printed number + unit pair`);
  } else if (storedDuration && paintedDuration !== storedDuration) {
    problems.push(`the duration paints ${JSON.stringify(paintedDuration)}, the row answers ${JSON.stringify(storedDuration)}`);
  }
  for (const other of controls.filter((f) => !f.name.startsWith(`admin-${prefix}`) && f.name.startsWith("admin-"))) {
    problems.push(`the ${prefix || "project"} form carries a foreign control ${other.name}`);
  }
  return problems;
}

async function main() {
  let witness = null;
  let chrome = null;
  let threw = null;
  let report = null;
  const root = baseUrl?.replace(/\/$/, "") ?? null;

  try {
    witness = await ensurePreview(root, log);
    const origin = witness.baseUrl;
    await waitForHttp(`${origin}/preview/health`, 20000);

    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push({
        text: params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception",
        scenario: active,
      });
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push({
        text: (params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "),
        scenario: active,
      });
    });
    page.cdp.on("Network.requestWillBeSent", (params) => {
      const target = params.request?.url ?? "";
      const method = params.request?.method ?? "";
      if (!target.includes("/api/")) return;
      // Checked before the project branch because the reserved path ends in "/preferences" too, and telling
      // the two rows apart is the whole subject of this unit.
      if (target.includes(APP_PATH)) {
        if (method === "GET") appReads.push({ method, url: target, scenario: active });
        else appWrites.push({ method, url: target, scenario: active });
      } else if (target.includes(PREFS_PATH)) {
        if (method === "GET") projectReads.push({ method, url: target, scenario: active });
        else projectWrites.push({ method, url: target, scenario: active });
      } else if (["POST", "PUT", "PATCH", "DELETE"].includes(method)
        && /\/api\/projects\/[^/]+\/(open|close)$/.test(target)) {
        sessionWrites.push({ method, url: target });
      } else if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
        otherWrites.push({ method, url: target, scenario: active });
      }
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const target = params.response?.url ?? "";
      if (!target.includes("/api/")) return;
      if (params.response.status >= 400) {
        apiFailures.push({ url: target, status: params.response.status, scenario: active });
      }
    });

    report = {
      contract: "cubi-adm004n-application-wide-prefs-v26.v1",
      baseUrl: origin,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      row: "parity ledger 4/8/28 family - ADM-004m's residual: the organization's row had a served route and no window control, and no browser had shown a project inheriting it",
      clauses: [
        "the organization's row is its own tab of the same dialog, it paints the eight printed General controls with the values the reserved route answered, and reading it writes nothing",
        "a privilege holder changes one control and saves: the write travels the reserved path, the reply names the tier, the row's own guard moves, the project's row does not, and the tab survives the rebuild the save causes",
        "a project with no row of its own then reads the organization's numbers on its own tab, with a banner naming where they came from and its own guard unchanged",
        "a project that saves its own tab wins over the organization's row - own row, else application row, else defaults, by presence - and the organization's row is untouched by that write",
        "a second administrator's write to the organization's row conflicts the dialog's stale guard, the tab reloads the row and shows the values that landed, and its next save succeeds on the guard it re-read",
        "the printed page's two halves on one served session: a viewer reads the organization's row and cannot edit it, the shell gives that user no Administration menu at all, and the walk wrote nothing outside the two rows it names",
      ],
      project: PROJECT,
      applicationPath: APP_PATH,
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      appWrites,
      appReads,
      projectWrites,
      projectReads,
      sessionWrites,
      otherWrites,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await page.navigate(`${origin}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    const adminClicked = await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "the admin persona login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project chooser", 90000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
    await sleep(1200);
    // Every label asserted below is the client's English half; the workspace starts in Persian.
    await pinWorkspaceLanguage(page, "en");
    await page.waitFor(`Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`, "repainted grid", 60000);
    await sleep(1500);

    const appBefore = await readRow(page, APP_PATH);
    const projectBefore = await readRow(page, PREFS_PATH);
    assert(appBefore.status === 200, `the reserved route refused its first read: ${JSON.stringify(appBefore)}`);
    assert(appBefore.scope === "defaults" && appBefore.revision === 0,
      `a fresh preview should hold no application-wide row: ${JSON.stringify(appBefore)}`);
    assert(projectBefore.scope === "defaults" && projectBefore.revision === 0,
      `a fresh preview should hold no project row either: ${JSON.stringify(projectBefore)}`);
    let appRevision = appBefore.revision;
    let projectRevision = projectBefore.revision;

    await scenario("01", "the organization's row is its own tab, and reading it writes nothing", async () => {
      await openAdministration(page);
      const tabs = await readSettledPaint(page, "the window as first opened");
      const button = tabs.tabButtons.find((entry) => entry.key === "application-preferences");
      assert(button, `the dialog paints no application-wide tab: ${JSON.stringify(tabs.tabButtons.map((b) => b.key))}`);
      assert(button.label === "Application-Wide Defaults", `tab caption: ${button.label}`);
      assert(tabs.tabButtons.filter((entry) => entry.key === "application-preferences").length === 1,
        "the organization's row is offered by more than one tab button");
      await openAdminTab(page, "application-preferences");
      const painted = await readSettledPaint(page, "the organization's tab after its click");
      assert(painted.appForm === true,
        `the organization's form did not paint: ${JSON.stringify({
          activeTab: painted.activeTab, painting: painted.appPainting.slice(0, 120),
          error: painted.appError.slice(0, 160), retry: painted.retry, notice: painted.notice.slice(0, 120),
        })}`);
      assert(painted.projectForm === false, "the project's form painted inside the organization's tab");
      // Two markers answer the same question at different moments: `data-admin-active-tab` on the body is the
      // rendered `state.tab` (workspace-administration.ts:7521) and exists once administration has answered,
      // while the window node's own `data-admin-tab` (:7471) is painted before the loading branch and so
      // survives the gap between the two repaints. With the mounted marker (:4966) they say this form belongs
      // to the mounted dialog, not a stray fragment.
      assert(painted.activeTab === "application-preferences", `painted tab: ${painted.activeTab}`);
      assert(painted.mounted === "true", `mounted window marker: ${JSON.stringify(painted.mounted)}`);
      assert(guardProblems(painted.appMeta, appRevision, null).length === 0,
        `painted guard: ${painted.appMeta}`);
      assert(/The organization has no application-wide row yet/.test(painted.appScope),
        `the banner does not name the tier a fresh preview answers: ${painted.appScope.slice(0, 200)}`);
      // The sentence is matched without the identifier that opens it: this dialog's hints cite the implementing
      // module inline (`workspace-administration.ts:6111` and :6358, both landed before this unit), and the
      // organization's hint marks the resolver's name in backticks. The rule the administrator reads is the
      // part worth pinning - that presence decides the tier - not the punctuation around the citation.
      assert(/answers own row, else application row, else shipped defaults, by presence rather than by content/
        .test(painted.appHint),
        `the hint does not state the resolution rule: ${painted.appHint.slice(0, 220)}`);
      assert(/view open to all users/.test(painted.appHint),
        `the hint drops the printed page's second half: ${painted.appHint.slice(-220)}`);
      assert(painted.appSave === "Save application-wide defaults", `Save caption: ${painted.appSave}`);
      assert(painted.appError === "", `the tab painted a read failure: ${painted.appError.slice(0, 200)}`);
      const problems = paintProblems(painted.appControls, "app-", appBefore);
      assert(problems.length === 0, `the tab does not paint the row the route answered:\n  ${problems.join("\n  ")}`);
      const decimals = painted.appControls.find((f) => f.name === "admin-app-decimals");
      assert(JSON.stringify(decimals?.options) === JSON.stringify(["0", "1", "2", "3", "4"]),
        `the decimals select: ${JSON.stringify(decimals?.options)}`);
      const fiscal = painted.appControls.find((f) => f.name === "admin-app-fiscal-month");
      assert(fiscal?.options?.length === 12, `twelve months to choose from: ${JSON.stringify(fiscal?.options)}`);
      const currency = painted.appControls.find((f) => f.name === "admin-app-currency");
      assert(currency?.maxlength === "3", `currency box guard: ${JSON.stringify(currency)}`);
      assert(painted.appControls.every((f) => f.disabled === false),
        "the privilege holder sees disabled controls: " + JSON.stringify(painted.appControls.filter((f) => f.disabled).map((f) => f.name)));
      await capture(page, "01-application-wide-tab-fresh");
      assert(appWrites.length === 0 && projectWrites.length === 0,
        `reading the dialog wrote a row: ${JSON.stringify({ appWrites, projectWrites })}`);
      return {
        readTier: appBefore.scope,
        readRevision: appBefore.revision,
        readKeys: appBefore.keyCount,
        tabCaption: button.label,
        tabCount: tabs.tabButtons.length,
        paintedControls: painted.appControls.map((f) => `${f.name}=${f.value}`).slice(0, 12),
        decimalsOffered: decimals?.options,
        meta: painted.appMeta,
        banner: painted.appScope.slice(0, 120),
        save: painted.appSave,
        preferencesPuts: 0,
        applicationPuts: 0,
      };
    });

    let writtenDecimals = null;
    await scenario("02", "saving the organization's tab writes that row only, and the tab survives the rebuild it causes", async () => {
      const current = String(appBefore.decimal_places);
      writtenDecimals = String(([0, 1, 2, 3, 4].find((v) => String(v) !== current) ?? 3));
      await page.setSelect(`${APP_FORM} select[name="admin-app-decimals"]`, writtenDecimals);
      await sleep(400);
      const drafted = await readSettledPaint(page, "the organization's form after the typing");
      assert(drafted.appControls.find((f) => f.name === "admin-app-decimals")?.value === writtenDecimals,
        `the draft lost the typing: ${JSON.stringify(drafted.appControls?.find((f) => f.name === "admin-app-decimals"))}`);
      const saved = await saveAdminForm(page, APP_FORM);
      assert(saved.notices.some((t) => /Application-wide defaults saved/i.test(t)),
        `no confirmation line: ${JSON.stringify(saved.notices)}`);
      // The rebuild is the interesting half: saving this row re-reads the project's, which rebuilds the
      // window, and the administrator has to land back on the tab they saved from.
      assert(saved.activeTab === "application-preferences",
        `the rebuild dropped the administrator off their tab: ${saved.activeTab}; bodies painted after the submit: ${JSON.stringify(saved.paintedBodies)}`);
      // Where the window ended up is not the whole claim. The defect this scenario was written against was a
      // repaint that carried the tab and the next one dropping it, and a final-state read cannot tell that
      // apart from a rebuild that never carried it: both answer "preferences". So every window the save
      // mounted has to have held the organization's tab, none of them excluded.
      assert(saved.paintedBodies.length > 0,
        "the save remounted the window without the observer seeing a single paint");
      assert(saved.paintedPaints >= saved.paintedBodies.length,
        `the observer dropped more paints than it recorded: ${saved.paintedPaints} nodes seen, ${JSON.stringify(saved.paintedBodies)}`);
      assert(saved.paintedBodies.every((entry) => entry.split(":")[1] === "application-preferences"),
        `the rebuild moved the administrator off their tab along the way: ${JSON.stringify(saved.paintedBodies)}`);
      const repainted = await readSettledPaint(page, "the organization's form after the rebuild");
      assert(repainted.appForm === true && repainted.projectForm === false,
        `after the rebuild the tab painted the wrong form: app=${repainted.appForm} project=${repainted.projectForm}`);

      const rowAfter = await readRow(page, APP_PATH);
      assert(rowAfter.status === 200, `the write's read-back failed: ${JSON.stringify(rowAfter)}`);
      assert(rowAfter.scope === "application", `the reply tier: ${rowAfter.scope}`);
      assert(rowAfter.revision === appRevision + 1, `the row's own guard: ${appRevision} -> ${rowAfter.revision}`);
      assert(rowAfter.decimal_places === Number(writtenDecimals), `stored decimals: ${rowAfter.decimal_places}`);
      // The row distinctness claim, on the wire and in the store: the project's own counter did not move,
      // and the only PUT of this scenario travelled the reserved path.
      const projectAfter = await readRow(page, PREFS_PATH);
      assert(projectAfter.revision === projectRevision,
        `the organization's Save moved the project's guard to ${projectAfter.revision}`);
      assert(appWrites.filter((entry) => entry.scenario === "02" && entry.method === "PUT").length === 1,
        `the organization's tab wrote more than once: ${JSON.stringify(appWrites)}`);
      assert(projectWrites.length === 0, `the organization's Save reached the project route: ${JSON.stringify(projectWrites)}`);
      appRevision = rowAfter.revision;

      // And after a full reload, from a document that never saw the write: the tab reads the stored row.
      await page.reload(`#cp-activity-grid tbody tr[data-activity-id]`, "workspace after reload");
      await sleep(1500);
      await openAdministration(page);
      await openAdminTab(page, "application-preferences");
      const reloaded = await readSettledPaint(page, "the organization's form in the reloaded document");
      // The guard the reloaded document paints has to be the stored one, and it has to name the writer the
      // stored row names - both read off the route rather than assumed from the persona's handle.
      assert(guardProblems(reloaded.appMeta, appRevision, rowAfter.updatedBy).length === 0,
        `guard after reload: ${reloaded.appMeta} vs stored ${JSON.stringify({ revision: rowAfter.revision, updatedBy: rowAfter.updatedBy })}`);
      const reloadProblems = paintProblems(reloaded.appControls, "app-", rowAfter);
      assert(reloadProblems.length === 0, `after reload the tab does not paint the stored row:\n  ${reloadProblems.join("\n  ")}`);
      assert(/the row a project with no row of its own reads/.test(reloaded.appHint),
        `the hint vanished on reload: ${reloaded.appHint.slice(0, 160)}`);
      await capture(page, "02-application-row-after-reload");
      return {
        typed: `decimals ${current} -> ${writtenDecimals}`,
        notices: saved.notices,
        bodiesAfterSave: saved.paintedBodies,
        paintsAfterSave: saved.paintedPaints,
        tierAfterWrite: rowAfter.scope,
        revisionAfterWrite: rowAfter.revision,
        carriedTabAfterRebuild: saved.activeTab,
        projectRevisionHeld: projectAfter.revision,
        applicationPuts: appWrites.filter((entry) => entry.method === "PUT").length,
        projectPuts: 0,
        repaintedAfterReload: reloaded.appControls
          .filter((f) => f.name.startsWith("admin-app-"))
          .map((f) => `${f.name}=${f.value}`)
          .slice(0, 12),
        metaAfterReload: reloaded.appMeta,
        updatedBy: rowAfter.updatedBy,
      };
    });

    await scenario("03", "a project with no row of its own reads the organization's numbers, and says so", async () => {
      const inherited = await readRow(page, PREFS_PATH);
      assert(inherited.status === 200, `the project read failed: ${JSON.stringify(inherited)}`);
      assert(inherited.scope === "application",
        `the resolver did not hand the project the organization's row: ${JSON.stringify(inherited)}`);
      assert(inherited.revision === projectRevision,
        `the project read carried the organization's guard (${inherited.revision}) instead of its own (${projectRevision})`);
      assert(inherited.decimal_places === Number(writtenDecimals),
        `the project answers ${inherited.decimal_places}, the organization stored ${writtenDecimals}`);

      await openAdministration(page);
      // Which tab the window opens on is no longer this scenario's claim: the carry main.ts performs after a
      // repaint keeps whatever tab the administrator was standing on, and scenario 02 left the window on the
      // organization's tab. Ask for the project's tab by name, then assert the dialog is on it.
      await openAdminTab(page, "preferences");
      const painted = await readSettledPaint(page, "the project tab in the reloaded document");
      assert(painted.activeTab === "preferences", `the dialog opened on ${painted.activeTab}`);
      assert(/the values shown come from the organization's application-wide row/.test(painted.projectScope),
        `the project tab does not name the tier it inherited: ${painted.projectScope.slice(0, 220)}`);
      const problems = paintProblems(painted.projectControls, "", inherited);
      assert(problems.length === 0, `the project tab does not paint the row that answered:\n  ${problems.join("\n  ")}`);
      // The guard stays the project's own even though the numbers are the organization's: the write that
      // follows is guarded on the row this project owns (administration_application.py:246-253), and a dialog
      // showing the organization's counter here would produce a conflict on the project's next Save. The
      // author the tail appends is the inherited row's - measured as "Revision 0 · preview-admin" on a project
      // that has never been written - so only the number is claimed.
      assert(guardProblems(painted.projectMeta, projectRevision, null).length === 0,
        `the project tab painted the organization's guard: ${painted.projectMeta}`);
      await capture(page, "03-project-tab-inherits");
      return {
        tier: inherited.scope,
        valuesFrom: `the organization's row at revision ${appRevision}`,
        ownGuard: inherited.revision,
        paintedMeta: painted.projectMeta,
        banner: painted.projectScope.slice(0, 140),
        painted: painted.projectControls
          .filter((f) => !f.name.startsWith("admin-app-"))
          .map((f) => `${f.name}=${f.value}`)
          .slice(0, 10),
        applicationPuts: appWrites.filter((entry) => entry.method === "PUT").length,
        projectPuts: 0,
      };
    });

    await scenario("04", "a project that saves its own tab keeps it: own row beats the organization's", async () => {
      const mine = String(([0, 1, 2, 3, 4].find((v) => String(v) !== writtenDecimals) ?? 1));
      await page.setSelect(`${PROJECT_FORM} select[name="admin-decimals"]`, mine);
      await sleep(400);
      const drafted = await readSettledPaint(page, "the project form after the typing");
      assert(drafted.projectControls.find((f) => f.name === "admin-decimals")?.value === mine,
        "the project draft lost the typing");
      const saved = await saveAdminForm(page, PROJECT_FORM);
      assert(saved.notices.some((t) => /Preferences saved/i.test(t)),
        `the project's own Save did not confirm: ${JSON.stringify(saved.notices)}`);
      const projectAfter = await readRow(page, PREFS_PATH);
      assert(projectAfter.status === 200, `the project read-back failed: ${JSON.stringify(projectAfter)}`);
      assert(projectAfter.scope === "project", `tier after the project's own write: ${projectAfter.scope}`);
      assert(projectAfter.revision === projectRevision + 1,
        `the project guard: ${projectRevision} -> ${projectAfter.revision}`);
      assert(projectAfter.decimal_places === Number(mine), `stored decimals: ${projectAfter.decimal_places}`);
      assert(projectWrites.filter((entry) => entry.scenario === "04" && entry.method === "PUT").length === 1,
        `the project tab wrote the reserved path: ${JSON.stringify(projectWrites)}`);
      const appPutsSoFar = appWrites.filter((entry) => entry.method === "PUT").length;
      assert(appPutsSoFar === 1, `the project's Save also wrote the organization's row (${appPutsSoFar} writes): ${JSON.stringify(appWrites)}`);
      projectRevision = projectAfter.revision;

      // The two rows now disagree on purpose, and the dialog has to show each one its own numbers.
      await openAdminTab(page, "application-preferences");
      const painted = await readSettledPaint(page, "the organization's tab beside the project's row");
      const orgRow = await readRow(page, APP_PATH);
      assert(orgRow.decimal_places === Number(writtenDecimals),
        `the organization's row lost its own value to the project's write: ${orgRow.decimal_places}`);
      assert(painted.appControls.find((f) => f.name === "admin-app-decimals")?.value === writtenDecimals,
        `the organization's tab shows the project's number: ${JSON.stringify(painted.appControls.find((f) => f.name === "admin-app-decimals"))}`);
      // Two rows that disagree are only useful if each tab says which one it is holding. The organization's tab
      // has to introduce itself as the organization's row; the sentence the project tab uses for the same tier
      // - "this project has no Admin Preferences row of its own" - is true there and wrong here.
      assert(/These are the organization's application-wide row/.test(painted.appScope),
        `the organization's tab did not name its own row: ${painted.appScope.slice(0, 200)}`);
      assert(/no Admin Preferences row of its own/.test(painted.appScope) === false,
        `the organization's tab borrowed the project banner: ${painted.appScope.slice(0, 160)}`);
      await openAdminTab(page, "preferences");
      const back = await readSettledPaint(page, "the project tab after the switch back");
      assert(/this project's own Admin Preferences row/.test(back.projectScope),
        `the project tab no longer claims its own row: ${back.projectScope.slice(0, 160)}`);
      assert(back.projectControls.find((f) => f.name === "admin-decimals")?.value === mine,
        "the project tab repainted the inherited value after its own save");
      await capture(page, "04-two-rows-two-numbers");
      return {
        typed: `project decimals ${writtenDecimals} -> ${mine}`,
        notices: saved.notices,
        projectTier: projectAfter.scope,
        projectRevision: projectAfter.revision,
        applicationTier: orgRow.scope,
        applicationRevision: orgRow.revision,
        sideBySide: {
          projectPaint: `admin-decimals=${back.projectControls.find((f) => f.name === "admin-decimals")?.value}`,
          applicationPaint: `admin-app-decimals=${painted.appControls.find((f) => f.name === "admin-app-decimals")?.value}`,
        },
        projectBanner: back.projectScope.slice(0, 120),
        applicationPutsTotal: appPutsSoFar,
      };
    });

    await scenario("05", "a second administrator moves the row: the dialog conflicts, reloads, and saves on the guard it re-read", async () => {
      // The tab has to be open before the other write lands. Arriving on the organization's tab reads its
      // row (workspace-administration.ts:7548 on the tab click, and the save's own re-read after it), so a
      // dialog that opens after the write simply holds the new guard and saves cleanly - which is what run 19
      // measured when this leg ordered the two the other way round ("Application-wide defaults saved." where
      // a conflict was asserted). The conflict only exists when the row moves under a tab that is already
      // showing it, so the premise is painted here rather than assumed: the guard on screen must equal the
      // revision the out-of-band write is about to spend.
      await openAdminTab(page, "application-preferences");
      const held = await readSettledPaint(page, "the organization's tab before the out-of-band write");
      assert(guardProblems(held.appMeta, appRevision, null).length === 0,
        `the dialog did not hold the guard the stale save is stale against: "${held.appMeta}", the row is at ${appRevision}`);
      const stolen = String((Number(appBefore.fiscal_year_start_month) % 12) + 1);
      const outOfBand = await applicationPut(page, { fiscal_year_start_month: Number(stolen) }, appRevision);
      assert(outOfBand.status === 200, `the out-of-band write failed: ${JSON.stringify(outOfBand)}`);
      assert(outOfBand.revision === appRevision + 1, `out-of-band revision: ${JSON.stringify(outOfBand)}`);
      appRevision = outOfBand.revision;

      // The dialog still holds the guard from before that write, so its next Save is a stale one.
      const later = String(([0, 1, 2, 3, 4].find((v) => String(v) !== writtenDecimals) ?? 4));
      await page.setSelect(`${APP_FORM} select[name="admin-app-decimals"]`, later);
      await sleep(400);
      const submitted = await saveAdminForm(page, APP_FORM);
      const refusal = submitted.notices.find((t) => /not saved/i.test(t)) ?? "";
      assert(/ADMIN_PREFERENCES_REVISION_CONFLICT/.test(refusal),
        `the stale save was not refused with the conflict code: ${JSON.stringify(submitted.notices)}`);
      const conflict = apiFailures.filter((entry) => entry.status === 409);
      assert(conflict.length === 1, `the stale write did not reach the wire as one conflict: ${JSON.stringify(apiFailures)}`);

      // The client's conflict branch re-reads the row it conflicted on, so the tab must now show the other
      // administrator's number and drop the one typed into it - the values, not the typing.
      const recovered = await readSettledPaint(page, "the organization's tab after the conflict");
      assert(guardProblems(recovered.appMeta, appRevision, null).length === 0,
        `after the conflict the tab still shows ${recovered.appMeta}`);
      const fiscal = recovered.appControls.find((f) => f.name === "admin-app-fiscal-month");
      assert(fiscal?.value === stolen, `the tab did not reload the value that landed: ${JSON.stringify(fiscal)}`);
      const decimals = recovered.appControls.find((f) => f.name === "admin-app-decimals");
      assert(decimals?.value === writtenDecimals,
        `a refused write left the typed number on screen: ${JSON.stringify(decimals)}`);
      const rowAfterRefusal = await readRow(page, APP_PATH);
      assert(rowAfterRefusal.decimal_places === Number(writtenDecimals)
        && rowAfterRefusal.fiscal_year_start_month === Number(stolen)
        && rowAfterRefusal.revision === appRevision,
        `the refused write changed the row: ${JSON.stringify(rowAfterRefusal)}`);
      await capture(page, "05-conflict-reloaded-row");

      // And the same Save works the second time, because the guard now matches the row.
      await page.setSelect(`${APP_FORM} select[name="admin-app-decimals"]`, later);
      await sleep(400);
      const saved = await saveAdminForm(page, APP_FORM);
      assert(saved.notices.some((t) => /Application-wide defaults saved/i.test(t)),
        `the retry after the conflict did not save: ${JSON.stringify(saved.notices)}`);
      const row = await readRow(page, APP_PATH);
      assert(row.revision === appRevision + 1, `retry revision: ${appRevision} -> ${row.revision}`);
      assert(row.decimal_places === Number(later), `retry stored decimals: ${row.decimal_places}`);
      assert(row.fiscal_year_start_month === Number(stolen),
        `the retry reset the field the other administrator had written: ${JSON.stringify(row)}`);
      appRevision = row.revision;
      // The project's own row is still the project's, at the value scenario 04 stored.
      const projectRow = await readRow(page, PREFS_PATH);
      assert(projectRow.revision === projectRevision && projectRow.scope === "project",
        `the organization's conflict dance reached the project's row: ${JSON.stringify(projectRow)}`);
      await capture(page, "05-application-row-after-retry");
      return {
        outOfBand: `${outOfBand.status} revision ${outOfBand.revision}`,
        refusal: refusal.slice(0, 180),
        conflictsOnTheWire: conflict.length,
        afterConflict: {
          meta: recovered.appMeta,
          fiscal: `admin-app-fiscal-month=${fiscal?.value}`,
          decimals: `admin-app-decimals=${decimals?.value}`,
        },
        retry: `${saved.notices.filter((t) => /saved/i.test(t)).slice(-1)[0] ?? ""}`.slice(0, 120),
        finalRevision: row.revision,
        finalValues: `decimals=${row.decimal_places} fiscal=${row.fiscal_year_start_month}`,
        projectRowHeld: `${projectRow.scope} at revision ${projectRow.revision}`,
        applicationPutsTotal: appWrites.filter((entry) => entry.method === "PUT").length,
      };
    });

    await scenario("06", "one row, two printed halves: a viewer reads what the editor wrote and is refused on the write", async () => {
      // Re-login in the same browser: the preview login mints a fresh session per persona, and the printed
      // page's "all users can view these settings" has to be measured on a session that cannot edit.
      // The browser still holds the admin cookie, and the login route answers a signed-in session with the
      // "You are signed in" card rather than the persona forms (src/construction_pm/preview/server.py:845-851),
      // so the session has to be spent first - the sequence activity-udf-values-v26.mjs:96-104 uses.
      await page.navigate(`${origin}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "signed-in card");
      const logoutStatus = await page.evaluate(
        `fetch("/preview/logout", { method: "POST", credentials: "include", redirect: "manual" })`
        + `.then((response) => response.status)`,
        { awaitPromise: true },
      );
      assert([0, 200, 302, 303].includes(logoutStatus), `unexpected logout status ${logoutStatus}`);
      await page.navigate(
        `${origin}/preview/login?next=%2Fapp%3Fview%3Dlive`,
        'form.persona button[name="role"][value="viewer"]',
        "viewer persona card after sign out",
      );
      const viewerClicked = await page.evaluate(`(() => {
        const button = document.querySelector('form.persona button[value="viewer"]');
        if (!button) return false;
        button.click();
        return true;
      })()`);
      assert(viewerClicked, "the viewer persona login button is missing");
      // The login POST redirects, so the chooser is not in the document yet when this returns. Measured on
      // run 22: asking for it immediately answered false, the click was skipped, and the activity rows never
      // came. Wait for either half of the landing - the chooser, or a session that went straight in.
      await page.waitFor(
        `Boolean(document.querySelector('[data-project-id="${PROJECT}"]'))`
        + ` || Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`,
        "the viewer either being offered the project or landing in it", 60000,
      );
      if (await page.evaluate(`Boolean(document.querySelector('[data-project-id="${PROJECT}"]'))`)) {
        await page.click(`[data-project-id="${PROJECT}"]`);
      }
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "viewer activity rows", 90000);
      await sleep(1200);

      // The shell's half: an account that cannot administer the project is never shown the window at all, so
      // the read-only paint of the dialog belongs to the client contract legs, and this half is the menu.
      const shell = await page.evaluate(`(() => {
        const trigger = document.querySelector('[data-desktop-menu="administration"]');
        const command = document.querySelector('[data-desktop-command="admin.preferences"]');
        if (trigger && trigger.getAttribute("aria-expanded") !== "true") trigger.click();
        return { trigger: Boolean(trigger), command: Boolean(command) };
      })()`);
      assert(!shell.trigger && !shell.command,
        `the viewer was offered the Administration menu: ${JSON.stringify(shell)}`);

      const readable = await readRow(page, APP_PATH);
      assert(readable.status === 200, `a viewer could not read the organization's row: ${JSON.stringify(readable)}`);
      assert(readable.scope === "application" && readable.revision === appRevision,
        `the viewer read a different row: ${JSON.stringify(readable)}`);
      assert(readable.decimal_places !== null, `the read carried no values: ${JSON.stringify(readable)}`);
      const refused = await applicationPut(page, { decimal_places: 0 }, appRevision);
      assert(refused.status === 403, `a viewer's write was not refused: ${JSON.stringify(refused)}`);
      assert(refused.code === "ADMIN_PERMISSION_DENIED", `refusal code: ${JSON.stringify(refused)}`);
      const stillThere = await readRow(page, APP_PATH);
      assert(stillThere.revision === appRevision && stillThere.decimal_places === readable.decimal_places,
        `the refused write moved the row: ${JSON.stringify(stillThere)}`);

      const puts = appWrites.filter((entry) => entry.method === "PUT").length;
      // 02: the dialog's Save. 05: the out-of-band write, the stale Save the dialog is refused, and its retry.
      // 06: the viewer's refused attempt. Anything else on this path is a write this walk did not decide on.
      assert(puts === 5, `expected five writes on the reserved path (one dialog Save, one out-of-band write, one refused stale Save, one retry, one refused viewer write), saw ${puts}: ${JSON.stringify(appWrites)}`);
      assert(appWrites.filter((entry) => entry.scenario === "05").length === 3,
        `the conflict scenario did not produce its three writes: ${JSON.stringify(appWrites.map((e) => `${e.scenario}/${e.method}`))}`);
      assert(projectWrites.filter((entry) => entry.method === "PUT").length === 1,
        `expected exactly the one project Save from scenario 04: ${JSON.stringify(projectWrites)}`);
      assert(otherWrites.length === 0, `something else was written: ${JSON.stringify(otherWrites)}`);
      assert(sessionWrites.every((entry) => /\/(open|close)$/.test(entry.url)),
        `unexpected session writes: ${JSON.stringify(sessionWrites)}`);
      assert(sessionWrites.length >= 2, "the two sessions never opened the project");
      assert(appReads.length >= 6, `the row was read back only ${appReads.length} times`);
      const stringExceptions = exceptions.map((entry) => entry.text ?? String(entry));
      assert(stringExceptions.length === 0, `page exceptions: ${JSON.stringify(stringExceptions).slice(0, 400)}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors).slice(0, 400)}`);
      await capture(page, "06-viewer-reads-and-is-refused");
      return {
        menuForViewer: shell,
        viewerRead: `${readable.status} ${readable.scope} at revision ${readable.revision}`,
        viewerValues: `decimals=${readable.decimal_places} fiscal=${readable.fiscal_year_start_month}`,
        viewerWrite: `${refused.status} ${refused.code}`,
        rowAfterRefusal: `${stillThere.scope} at revision ${stillThere.revision}`,
        applicationPuts: puts,
        projectPuts: projectWrites.filter((entry) => entry.method === "PUT").length,
        applicationReads: appReads.length,
        otherWrites: 0,
        sessionWrites: sessionWrites.map((entry) => `${entry.method} ${entry.url.replace(/^.*\/api\//, "api/")}`),
        exceptions: 0,
        consoleErrors: 0,
      };
    });
  } catch (error) {
    threw = error;
  } finally {
    // Release before the write, the way CB-58 pins it: a preview stopped after the artifact is
    // serialised can keep the runner's port while the stamp certifies only the survivors.
    let releaseFailure = null;
    try {
      if (chrome?.stop) await chrome.stop();
      if (witness?.stop) await witness.stop();
    } catch (error) {
      releaseFailure = error;
    }
    if (report) {
      // A leg that threw never records itself, and stampWitnessReport would certify the surviving
      // legs as passed. The CI verdict step reads that as GREEN, so an aborted run is recorded as
      // its missing legs failing instead - the contract is six named scenarios.
      for (const id of SCENARIO_IDS) {
        if (scenarios.some((entry) => entry.id === id)) continue;
        scenarios.push({
          id,
          name: `${id} did not complete`,
          at: new Date().toISOString(),
          status: "failed",
          reason: String(threw?.message ?? threw ?? "the run stopped before this scenario").slice(0, 300),
        });
      }
      // The conflict and the refusal are the witness's own assertions, not noise, so attribution consumes
      // them against the scenario that asked for them (witness-boot.mjs:140-185) and leaves the judged field
      // holding only what it could not explain - which is what the CI gate reads
      // (docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs:106-109). The judged field must not be
      // re-assigned after the call.
      // Printed before the noise asserts below because those throw, and an aborting finally replaces the
      // leg's own reason with the accounting error - which is what the first local run of this harness
      // did: the log showed only `unusedClaims: 2` and hid the scenario 01 assertion that ended the walk.
      if (threw) log(`first failure: ${String(threw?.stack ?? threw).slice(0, 1500)}`);
      const attribution = attributeWitnessNoise(report, "apiFailures", [
        { scenario: "05", urlPath: APP_PATH, status: 409, count: 1, reason: "the stale-guard Save scenario 05 asserts the conflict on, then recovers from" },
        { scenario: "06", urlPath: APP_PATH, status: 403, count: 1, reason: "the viewer write scenario 06 asserts is refused by the named privilege" },
      ]);
      report.noiseAttribution = attribution;
      assert(attribution.unclaimed === 0 && attribution.unusedClaims === 0,
        `noise the walk cannot account for: ${JSON.stringify(attribution)}`);
      assert(report.apiFailures.length === 0,
        `the judged apiFailures field must shrink to the unexplained set, it holds ${report.apiFailures.length}`);
      report.paintGapReads = gapReads;
      report.scenarios = scenarios;
      report.screenshots = screenshots;
      report.exceptions = exceptions;
      report.consoleErrors = consoleErrors;
      report.appWrites = appWrites;
      report.appReads = appReads;
      report.projectWrites = projectWrites;
      report.projectReads = projectReads;
      report.sessionWrites = sessionWrites;
      report.otherWrites = otherWrites;
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
      log(`noise: ${JSON.stringify(attribution)}`);
      log(`post-write reads that landed in a repaint gap: ${gapReads}`);
    }
    if (releaseFailure) log(`release: ${String(releaseFailure?.message ?? releaseFailure)}`);
  }
  if (threw) {
    log(`FAILED: ${threw?.stack ?? threw}`);
    process.exit(1);
  }
  log(`${report.passed}/${scenarios.length} scenarios passed`);
  process.exit(0);
}

await main();
