/**
 * Line 1, ADM-004p — the tenant-wide Global Activity Codes window (Help v26 ch. 3, printed pp. 145-148),
 * walked in Chromium against the served preview for the first time, and used to witness the one sentence
 * this unit exists to make true: a code defined as Global belongs to the tenant, not to the project that
 * happened to be open when it was typed.
 *
 * What Help says, and where the corpus proves it (docs/reference/help, footer-named pages):
 *   The pp.145-148 section defines the activity-code family's third dictionary: "Defining Global Activity
 *   Codes and Values and Values Colors", with the two procedures "Create global activity codes" and "Create
 *   global activity code values". The menu path is Enterprise > Activity Codes, and the dialog it opens -
 *   Activity Code Definitions - carries a Scope picker whose values include the enterprise, a Max Length
 *   field, a Colour column for the values, and Shift Up/Down and Delete. Those five controls are what parity
 *   register rows 127-135 are written against. ADM-004p shipped the tenancy; ADM-004q shipped the colour column
 *   and the edit verb, so seven of those rows can move now and the two delete rows cannot - no route answers a
 *   delete on a stored code - and this walk is what shows the difference rather than asserts it.
 *   G57530-01 p. 63 and G57535-02 p. 483 are the privilege matrix pages carrying Add / Edit / Delete Global
 *   Activity Codes; only "sp-project-manager" is seeded with the edit box (security_profiles.py:325), and
 *   add implies edit and edit implies delete in the catalogue itself (security_privileges.py:247-267).
 *
 * What the unit changed, and which layer each claim belongs to:
 *   src/construction_pm/http/project_lifecycle_routes.py:11079-11090 - a body that says GLOBAL is now filed
 *   at `global_catalogue_scope(context.tenant_id)` instead of the opened project's scope; the sentinel is
 *   `GLOBAL_CATALOGUE_PROJECT_ID` at src/construction_pm/p6_code_repository.py:24-25 and the merged read is
 *   `P6CodeAPI.definitions`. src/construction_pm/privilege_gates.py:807-816, :878 divert a Global write to
 *   the Chapter 8 box. Client side: apps/web/src/workspace-code-dictionary.ts owns the three windows' words,
 *   scope filter and validator; workspace-dialogs.ts:3411 paints the window; main.ts:5489-5557 sends the
 *   write and re-reads before it reports a stored row.
 *   Those layers are already proven below the browser: tests/test_adm004p_global_codes_wire.py drives the
 *   served route (accepted GLOBAL write, cross-project read, the profile refusal PRIVILEGE_DENIED), and
 *   apps/web/src/workspace-code-dictionary.test.ts drives the parser, the filter and the sentences. Neither
 *   can show what this walk shows: that the rail command a real click lands on opens a real window, that the
 *   rows in that window are the served list and not the client's own guess, that the body a real browser
 *   sends carries the tenant key rather than the project id, and that a second project in the same tenant
 *   reads the same row back through the same window with nothing written from there.
 *
 * The boundary this unit was given, and which decides what stays red here: a colour, an edit or a delete is
 * not witnessed by the window being quiet about them. Scenario 05 therefore proves the absence twice - the
 * control census finds nothing, then a control planted in the DOM by the walk is found by the same census -
 * and then asks the served route itself for the verbs it has no handler for.
 *   ADM-004q rewrote that last half-sentence, so this file moved with it. PUT on the row path now has a
 *   route (src/construction_pm/http/project_lifecycle_routes.py:11100-11162), which is what scenarios 07-09
 *   walk, and the row path answers 404 ROUTE_NOT_FOUND for PATCH and DELETE only. The controls scenario 05
 *   counts as absent are absent *before a Modify press*: the Color column, the Modify control and the edit
 *   block are counted as present in the same leg, because a witness that kept asserting their absence would
 *   be certifying the product ADM-004p shipped rather than the one on this branch. That is how parity rows
 *   130-133 (Assign color, Edit codes, Edit values, Edit color) leave GAP under D-742, while 134-135 (Delete
 *   codes, Delete values) stay GAP on the re-measured ground this file still measures: no route can remove a
 *   stored row, and the create legs 01-04 stay true because the row this walk writes is still written once.
 *
 * Nine scenarios, all of them required - six that ADM-004p booked, three that ADM-004q added:
 *   01 the Dictionaries rail section is off a first-run rail, the product's own Customize brings it back,
 *      and dict.global-codes opens a window that says what it stores and where.
 *   02 the empty state is a scope filter over rows that exist: one project-scope activity code is planted on
 *      the same route, and the window still lists nothing while the wire lists that row.
 *   03 Add issues exactly one POST, whose body names the tenant and whose response names the catalogue's
 *      sentinel project and revision 0; the row appears only after the re-read returns it.
 *   04 the tenant claim: the same row is listed by the same window on preview-nse-02, with no write of any
 *      kind sent from that project, and the row's own scope still names the sentinel, not either project.
 *   05 the controls this contract still cannot store are absent before any Modify press, ADM-004q's two
 *      ships are counted as present in the same census, a planted mutant proves the census can see a control
 *      it adds, and PATCH and DELETE on the row path are refused by the route, not by the client.
 *   06 a viewer session presses the same Add: the served gate refuses, the window renders the served code in
 *      the operator's own language instead of a fake success, and a reload proves nothing was stored.
 *   07 the Color column: the hex the read returned is the hex the swatch paints, one Store changes press
 *      issues exactly one PUT whose body is the whole row, and the re-read, an explicit Reload, the wire and
 *      the tenant's other project all report the painted colour back.
 *   08 the code's name is editable and its identity is not: the window renames the row it can see, the edit
 *      block offers no field for an identity column, and a hand-made PUT that moves the row between windows
 *      answers 409 IMMUTABLE_CODE_IDENTITY and changes nothing the reload can see.
 *   09 a viewer session edits the same row: what the client can predict it refuses without a wire call, what
 *      only the route knows comes back 403, and the served refusal is what disables the colour column - the
 *      rule Help states as a disabled column, asserted as the shipped client's rule rather than as a
 *      remembered answer, with the stored colour and name read back untouched afterwards.
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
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
const OTHER = "preview-nse-02";
// The artifact directory is the harness stem: .github/workflows/line5-browser-witness.yml:291-305 derives
// the verdict target as "apps/web/e2e/artifacts/$base" with base = the file name minus .mjs.
const STEM = "adm004p-global-activity-codes-v26";
const outDir = join(artifactsDir, STEM);
mkdirSync(outDir, { recursive: true });

const repoRoot = join(import.meta.dirname, "..", "..", "..");
const readSource = (rel) => readFileSync(join(repoRoot, rel), "utf8").replace(/\r\n/g, "\n");

/**
 * The catalogue's identity, read out of the module that defines it rather than repeated here.
 *
 * p6_code_repository.py:24-25, :30 is the only place these three values are allowed to be spelled: the comment
 * above it says a second spelling of the same project id is how one shared catalogue becomes two. A witness
 * that typed "__global_catalogue__" itself would keep passing after a rename that broke every reader, so the
 * walk reads the constant and then demands that the served response agree with it.
 */
const SERVER_CONSTANTS = (() => {
  const source = readSource("src/construction_pm/p6_code_repository.py");
  const sentinel = /GLOBAL_CATALOGUE_PROJECT_ID = "([^"]+)"/.exec(source);
  const revision = /GLOBAL_CATALOGUE_REVISION = (\d+)/.exec(source);
  const scopeKind = /GLOBAL_SCOPE_KIND = "([^"]+)"/.exec(source);
  if (!sentinel || !revision || !scopeKind) {
    throw new Error("p6_code_repository.py no longer publishes the sentinel, its revision and GLOBAL_SCOPE_KIND");
  }
  return { sentinel: sentinel[1], revision: Number(revision[1]), globalScopeKind: scopeKind[1] };
})();

/** Both halves of the read contract, derived so a one-sided version bump reddens this walk instead of passing it. */
const CONTRACT = (() => {
  const client = /export const P6_CODE_API_VERSION = "([^"]+)"/.exec(readSource("apps/web/src/workspace-codes.ts"));
  const server = /^P6_CODE_API_VERSION = "([^"]+)"/m.exec(readSource("src/construction_pm/p6_code_api.py"));
  if (!client || !server) throw new Error("the p6 code contract version is not published on one side");
  if (client[1] !== server[1]) {
    throw new Error(`the client reads ${client[1]} and the server writes ${server[1]}`);
  }
  return client[1];
})();

/**
 * The rail's own first-run rule, read from the registry and the generated Help list.
 *
 * CB-62b took the Dictionaries section off the default rail because Help ch. 2 closes that section with
 * "By default, this toolbar is not displayed." (workspace-toolbar-registry.ts:68), while the command inside
 * it is visible-by-default because the audited join finds no "Displays by default? = No" row for it. The
 * scenario-01 census below measures both halves on screen; this pair makes sure the measurement is aimed at
 * the shipped rule and not at a remembered one.
 */
const RAIL_FIRST_RUN = (() => {
  const registry = readSource("apps/web/src/workspace-toolbar-registry.ts");
  const family = /\{ id: "dictionaries"[^\n]*?defaultVisible: (true|false)/.exec(registry);
  if (!family) throw new Error('the registry no longer states a defaultVisible for the "dictionaries" family');
  const command = registry.includes('cmd("dict.global-codes"');
  if (!command) throw new Error('the registry no longer publishes "dict.global-codes"');
  const hidden = readSource("apps/web/src/toolbar-icon-first-run.generated.ts");
  return { familyDefaultVisible: family[1] === "true", commandHidden: hidden.includes('"dict.global-codes"') };
})();

/** The sentences the window owns, read from the module that writes them so a rewrite cannot pass unseen. */
const WINDOW_WORDS = (() => {
  const source = readSource("apps/web/src/workspace-code-dictionary.ts");
  const block = /"global-codes": \{([\s\S]*?)\n  \},\n\};/.exec(source);
  if (!block) throw new Error('workspace-code-dictionary.ts no longer carries a "global-codes" word record');
  const firstString = (label) => {
    const match = new RegExp(`${label}: \\[\\s*"((?:[^"\\\\]|\\\\.)*)"`).exec(block[1]);
    if (!match) throw new Error(`the window's word record no longer publishes ${label}`);
    return JSON.parse(`"${match[1]}"`);
  };
  const title = firstString("title");
  const limits = firstString("absent");
  const scopeNote = firstString("scopeNote");
  if (!title || limits.length < 120 || scopeNote.length < 80) {
    throw new Error("the window's word record shrank below the sentences this walk pins");
  }
  return { title, limits, scopeNote };
})();

/**
 * Every derived name this walk reads has to exist.
 *
 * Run 51877846260 died on `SERVER_CONSTANTS.globalScopeKind` while the block above published the value under
 * `scopeKind`. `undefined === "GLOBAL"` is a red that describes the harness and says nothing about the product,
 * and the same typo did something worse in scenario 02: a filter against `undefined` matches no row, so the
 * claim "the tenant catalogue is empty" could not have been false. Names are checked once, at import, before
 * the browser starts; a rename that outruns this file becomes an import error rather than a silent pass.
 */
for (const [source, names] of [["SERVER_CONSTANTS", SERVER_CONSTANTS], ["RAIL_FIRST_RUN", RAIL_FIRST_RUN], ["WINDOW_WORDS", WINDOW_WORDS]]) {
  for (const [name, value] of Object.entries(names)) {
    if (value === undefined || value === null || value === "") throw new Error(`${source}.${name} published nothing: ${JSON.stringify(value)}`);
  }
}

/** The rows this walk writes. Chosen so no preview seed can already hold them. */
const CODE_ID = "ADM004PGLOB";
const CODE_NAME = "Adm004p Witness Global Code";
const VALUE_ID = "ADM004PV";
const VALUE_TEXT = "WitnessValue";
const PLANT_ID = "ADM004PPLNT";
const REFUSED_ID = "ADM004PVIEW";

/**
 * ADM-004q's markers. The colour a value without one paints is read out of the module that declares it, for
 * the same reason the sentinel is: a walk that retyped "#0000FF" would keep passing after a rename that left
 * every swatch in the product painting something else. PAINT_COLOUR is the colour this walk chooses - not the
 * default, not white, so a write that stored either of those by accident is caught by the read-back.
 */
const CODE_DEFAULT_COLOUR = (() => {
  const match = /export const P6_CODE_VALUE_COLOUR_DEFAULT = "([^"]+)"/.exec(readSource("apps/web/src/workspace-codes.ts"));
  if (!match) throw new Error("workspace-codes.ts no longer publishes the colour a value without one paints");
  return match[1];
})();
const PAINT_COLOUR = "#FF8800";
const PAINT_COLOUR_LOWER = PAINT_COLOUR.toLowerCase();
const EDITED_NAME = "Adm004q Witness Renamed";

const FAMILY = "dictionaries";
const COMMAND = "dict.global-codes";
const NAME = "global-codes";
const DIALOG = 'dialog[data-desktop-dialog="global-codes"]';
const CODES_PATH_A = `/api/projects/${PROJECT}/p6/codes`;
const CODES_PATH_B = `/api/projects/${OTHER}/p6/codes`;
const ROW_PATH_A = `${CODES_PATH_A}/${CODE_ID}`;
const ROW_PATH_B = `${CODES_PATH_B}/${CODE_ID}`;
const DICTIONARY_PATHS = [CODES_PATH_A, CODES_PATH_B, ROW_PATH_A, ROW_PATH_B];
const SESSION_WRITE = /\/api\/projects\/[^/]+\/(open|close)$/;
const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07", "08", "09"];

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiRequests = [];
const responses = [];
const codesWrites = [];
const rowEdits = [];
const verbProbes = [];
const sessionWrites = [];
const authRequests = [];
const otherWrites = [];
const scenarios = [];
const screenshots = [];

/** Which scenario a captured line of noise belongs to, for the attribution pass at the end. */
let active = null;

/** The tenant and revision the page's own session was opened with, read off the served /open response. */
let scope = null;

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

/** The path a captured request was made on, without the origin whose port the preview picks per run. */
function pathOf(entry) {
  return String(entry.url).replace(/^https?:\/\/[^/]+/, "").split("?")[0];
}

/** Captured requests whose path is exactly this one, so a nested id cannot borrow a neighbouring route's count. */
function requestsTo(path, method = null) {
  return apiRequests.filter((entry) => pathOf(entry) === path && (!method || entry.method === method));
}

/** The response a captured request earned, once the body had landed. */
function responseFor(entry) {
  return responses.find((candidate) => candidate.requestId === entry.requestId) ?? null;
}

/**
 * Wait until every /api/ response this walk has been told about has also had its body read.
 *
 * `Network.loadingFinished` is where the body is fetchable, and it arrives after the scenario's own wait on
 * the DOM: the window can paint the stored row before the artifact knows what the POST answered. Counting
 * writes without that wait is how a witness ends up asserting on a response it has not read.
 */
async function settleResponses(ms = 6000) {
  const until = Date.now() + ms;
  for (;;) {
    const pending = apiRequests.filter((entry) => (
      ["POST", "PUT", "PATCH", "DELETE"].includes(entry.method)
      && !responses.some((candidate) => candidate.requestId === entry.requestId)
    ));
    if (!pending.length || Date.now() > until) return pending.length;
    await sleep(150);
  }
}

/** The POSTs to one of the two dictionary collections, with what was sent and what the route answered. */
function codesPosts() {
  return codesWrites.map((entry) => ({
    method: entry.method,
    path: pathOf(entry),
    scenario: entry.scenario,
    sent: (() => { try { return JSON.parse(entry.body || "null"); } catch { return null; } })(),
    status: entry.response?.status ?? null,
    answer: entry.response?.json ?? null,
  }));
}

/** The PUTs to the one stored row this walk edits: what was sent, what answered, and which leg sent it. */
function rowEditRecords() {
  return rowEdits.map((entry) => ({
    method: entry.method,
    path: pathOf(entry),
    scenario: entry.scenario,
    sent: (() => { try { return JSON.parse(entry.body || "null"); } catch { return null; } })(),
    status: entry.response?.status ?? null,
    answer: entry.response?.json ?? null,
  }));
}

/**
 * Everything the window shows, read off the served DOM, including the controls Help draws and this contract
 * does not. The census is deliberately wide (every button, input and select in the dialog) so a colour picker
 * or a Delete added later is counted rather than missed by a narrower query.
 */
async function windowState(page) {
  return page.evaluate(`(() => {
    const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return { present: false };
    const actives = [...dialog.querySelectorAll("button, [role=button], select, input, a")];
    const labelOf = (node) => [
      node.textContent, node.value, node.getAttribute("aria-label"), node.getAttribute("title"),
      node.getAttribute("name"), node.type,
    ].filter(Boolean).join(" ");
    const named = (pattern) => actives.filter((node) => pattern.test(labelOf(node)));
    const notes = (selector) => text(dialog.querySelector(selector));
    return {
      present: true,
      open: dialog.open === true,
      locale: dialog.dataset.locale ?? null,
      heading: text(dialog.querySelector("h2")),
      area: dialog.querySelector('input[name="codeDictionaryArea"]')?.value ?? null,
      rows: [...dialog.querySelectorAll("[data-code-row]")].map((row) => ({
        id: row.dataset.codeRow ?? "",
        cells: [...row.querySelectorAll("td")].map((cell) => text(cell)),
        values: [...row.querySelectorAll("[data-code-value]")].map((cell) => cell.dataset.codeValue ?? ""),
        // ADM-004q, row by row: a chip has to name the value it colours and a Modify has to name the row it
        // opens, or a count that adds up proves nothing about which row carries which colour.
        colours: [...row.querySelectorAll("[data-code-colour]")].map((chip) => chip.dataset.codeColourValue ?? ""),
        colourFor: [...row.querySelectorAll("[data-code-colour]")].map((chip) => chip.dataset.codeColour ?? ""),
        modifyFor: row.querySelector('button[name="editCodeId"]')?.value ?? null,
        modifyDisabled: row.querySelector('button[name="editCodeId"]')?.disabled === true,
      })),
      listTable: Boolean(dialog.querySelector("[data-code-dictionary-list]")),
      empty: notes("[data-code-dictionary-empty]"),
      notice: notes("[data-code-dictionary-notice]"),
      refusal: notes("[data-code-dictionary-refusal]"),
      error: notes("[data-code-dictionary-error]"),
      hierarchy: notes("[data-code-dictionary-hierarchy]"),
      limits: notes("[data-code-dictionary-limits]"),
      scopeNote: notes("[data-code-dictionary-scope]"),
      busy: Boolean(dialog.querySelector("[data-code-dictionary-busy]")),
      fields: ["codeId", "name", "valueId", "value", "description"].map((key) => (
        dialog.querySelector('input[name="' + key + '"]')?.value ?? null
      )),
      buttons: [...dialog.querySelectorAll('button[name="codeDictionaryAction"]')].map((button) => ({
        value: button.value, disabled: button.disabled === true,
      })),
      // Help's five controls, counted the same way whether or not the product ships them.
      colourControls: named(/colour|color/i).length,
      maxLengthControls: named(/max\\s*length/i).length,
      editControls: named(/\\bedit\\b|\\brename\\b|\\bupdate\\b/i).length,
      deleteControls: named(/\\bdelete\\b|\\bremove\\b/i).length,
      shiftControls: named(/shift up|shift down/i).length,
      scopePicker: actives.filter((node) => node.tagName === "SELECT" && /scope/i.test(labelOf(node))).length,
      // Counted on option elements, not on the dialog's text: the window's own limits sentence names EPS in
      // admitting that no EPS scope can be stored, so a text search there would report a picker that is not drawn.
      epsOptions: [...dialog.querySelectorAll("option")].filter((node) => /\\bEPS\\b/i.test(node.textContent ?? "")).length,
      colorInputs: dialog.querySelectorAll('input[type="color"]').length,
      // ADM-004q's two ships, counted with the same instrument Help's five are counted with, so "absent" and
      // "present" in this artifact come from one query rather than from two standards.
      colourChips: dialog.querySelectorAll("[data-code-colour]").length,
      modifyControls: dialog.querySelectorAll('button[name="editCodeId"]').length,
      editBlocks: dialog.querySelectorAll("[data-code-dictionary-edit]").length,
      editTarget: dialog.querySelector("[data-code-dictionary-edit]")?.dataset.codeEditTarget ?? null,
      editName: dialog.querySelector('input[name="editName"]')?.value ?? null,
      editGridRows: [...dialog.querySelectorAll("[data-code-edit-row]")].map((row) => ({
        valueId: row.dataset.codeEditRow ?? "",
        colour: row.querySelector('input[type="color"]')?.value ?? null,
        colourDisabled: row.querySelector('input[type="color"]')?.disabled === true,
        chip: row.querySelector("[data-code-colour]")?.dataset.codeColourValue ?? null,
        value: row.querySelector('input[name^="editValue__"]')?.value ?? null,
      })),
      // The Add row is the draft's own half: a refused edit is expected to show what was typed in it.
      addRow: ["newValueId", "newValue", "newDescription"].map((key) => (
        dialog.querySelector('input[name="' + key + '"]')?.value ?? null
      )),
      addRowDisabled: dialog.querySelector('input[name="newValue"]')?.disabled === true,
      colourNote: text(dialog.querySelector("[data-code-colour-note]")),
      editRefusal: text(dialog.querySelector("[data-code-edit-refusal]")),
      // The identity columns are not inputs, and this says so by counting them: a field named editScopeKey
      // would let a window move a row between subject areas, which is the thing the route refuses 409.
      identityFields: [...dialog.querySelectorAll("input, select")].filter((node) => (
        /^(editSubjectArea|editScopeKind|editScopeKey|subjectArea|scopeKind|scopeKey)$/i.test(node.name ?? "")
      )).length,
      // The walk's own mutant, so an absence census that cannot see a planted control is worthless.
      mutantCount: dialog.querySelectorAll("[data-adm004p-mutant]").length,
    };
  })()`);
}

/** The four answer bands, trimmed to what a press is expected to move. */
function bands(state) {
  return {
    notice: state.notice.slice(0, 160),
    refusal: state.refusal.slice(0, 160),
    error: state.error.slice(0, 160),
    editRefusal: state.editRefusal.slice(0, 160),
    busy: state.busy,
    editBlocks: state.editBlocks,
  };
}

/** One string per band set, so a press is witnessed by the window saying something it had not said. */
function bandKey(state) {
  return [state.notice, state.refusal, state.error, state.editRefusal].join(" ");
}

/**
 * The sentence the shipped module paints for one served dictionary code.
 *
 * Read out of workspace-code-dictionary.ts, not retyped: CODE_DICTIONARY_ERROR_CODES maps a code to
 * `[english, persian]` (:349 onward) and describeCodeDictionaryError falls back to a sentence that does name the
 * raw code (:454-459). Scenarios 06 and 09 need the distinction because the mapped sentences for
 * AUTHORIZATION_DENIED (:431) and PRIVILEGE_DENIED (:438) contain no code at all - demanding the code there
 * would assert prose this unit does not own, and would fail on a product that is behaving exactly as shipped.
 * The four numbers moved once in this branch and nowhere else: ADM-004q added rows above them to the same map
 * (the edit verb's own refusals), so a walk that kept citing the old lines would be citing blank space.
 */
function mappedDictionaryError(code) {
  const source = readSource("apps/web/src/workspace-code-dictionary.ts");
  const fallback = `The dictionary read or write failed: ${code}`;
  if (!/^[A-Z][A-Z0-9_]*$/.test(code)) throw new Error(`the served code ${JSON.stringify(code)} is not the shape the dictionary renders`);
  const start = source.indexOf(`  ${code}: [`);
  if (start < 0) return fallback;
  const first = /\[\s*"((?:[^"\\]|\\.)*)"/.exec(source.slice(start, start + 2000));
  if (!first) throw new Error(`${code} is listed in CODE_DICTIONARY_ERROR_CODES without a readable English sentence`);
  return JSON.parse(`"${first[1]}"`);
}

/** The served dictionary, read through the canonical route from inside the page's own session. */function codesReader(page, projectPath) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(projectPath)}, {
      method: "GET", credentials: "same-origin",
      headers: ${JSON.stringify({ Accept: "application/json" })},
    });
    const body = response.status === 200 ? await response.json().catch(() => null) : null;
    return {
      status: response.status,
      contract: body?.contract_version ?? null,
      codes: Array.isArray(body?.codes) ? body.codes.map((entry) => ({
        id: entry?.code?.code_id ?? "",
        name: entry?.code?.name ?? "",
        area: entry?.code?.subject_area ?? "",
        scopeKind: entry?.code?.scope_kind ?? "",
        scopeKey: entry?.code?.scope_key ?? "",
        rowProject: entry?.scope?.project_id ?? "",
        rowTenant: entry?.scope?.tenant_id ?? "",
        rowRevision: entry?.scope?.project_revision ?? null,
        values: (entry?.code?.values ?? []).map((item) => item.value_id ?? ""),
        // ADM-004q: the same list with the three columns the edit contract carries, so a colour claim can be
        // checked against the route rather than against the swatch that is supposed to agree with it.
        codeValues: (entry?.code?.values ?? []).map((item) => ({
          valueId: item?.value_id ?? "", value: item?.value ?? "", colour: item?.colour ?? null,
        })),
      })) : null,
    };
  })()`, { awaitPromise: true });
}

/**
 * The walk's own write instrument: the same route, the same session, the same headers the client sends.
 *
 * Three legs need a request the window cannot make - a project-scope control row in 02, the two verbs that
 * still have no route in 05, and the identity-moving PUT in 08 that the edit block refuses to draw a field for
 * - and each has to be honest about who sent it. The CSRF token is read from the
 * readable cookie exactly as apps/web/src/csrf.ts:30-42 does, and the three context headers are the ones
 * client.ts:197-203 sends, taken from the served /open response rather than typed.
 */
async function inPageRequest(page, method, path, body) {
  assert(scope, "the walk asked for an in-page request before it had read the served session scope");
  const headers = {
    "Content-Type": "application/json",
    "X-Tenant-Id": scope.tenantId,
    "X-Project-Id": scope.projectId,
    "X-Project-Revision": String(scope.revision),
  };
  return page.evaluate(`(async () => {
    const pair = (document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("cubi_csrf="))) ?? "";
    const token = pair.slice("cubi_csrf=".length);
    const headers = ${JSON.stringify(headers)};
    if (token) headers["X-CSRF-Token"] = token;
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)}, credentials: "same-origin", headers,
      body: ${JSON.stringify(JSON.stringify(body ?? {}))},
    });
    const text = await response.text();
    let json = null;
    try { json = JSON.parse(text); } catch { json = null; }
    return { status: response.status, json, code: json?.code ?? null, raw: text.slice(0, 240) };
  })()`, { awaitPromise: true });
}

/**
 * What the browser itself keeps about the tenant catalogue, in either storage, under any key.
 *
 * A row filed at the catalogue's sentinel is shared because every project reads it back from the service, not
 * because the client remembered it. localStorage and sessionStorage outlive a re-login in the same Chromium
 * profile, so a cached copy would let the viewer session in scenario 06 appear to read the tenant catalogue
 * while answering itself. This scans for the walk's own identifiers rather than trusting the read to be a read.
 */
async function storageScan(page) {
  const needles = [CODE_ID, PLANT_ID, REFUSED_ID, CODE_NAME, VALUE_TEXT, EDITED_NAME, PAINT_COLOUR];
  return page.evaluate(`(() => {
    const buckets = [];
    for (const kind of ["localStorage", "sessionStorage"]) {
      let store = null;
      try { store = window[kind]; } catch { store = null; }
      if (!store) continue;
      for (const key of Object.keys(store)) {
        const value = store.getItem(key) ?? "";
        buckets.push({ kind, key, length: value.length, hits: ${JSON.stringify(needles)}.filter((needle) => (key + value).includes(needle)) });
      }
    }
    return { keys: buckets.length, markerHits: buckets.filter((entry) => entry.hits.length), buckets: buckets.slice(0, 40) };
  })()`);
}

/** Which rail rows the page holds, so a first-run claim is measured and not remembered. */
async function railCensus(page) {
  return page.evaluate(`(() => {
    const family = document.querySelector('[data-tool-family="' + ${JSON.stringify(FAMILY)} + '"]');
    const row = document.querySelector('[data-tool-family="' + ${JSON.stringify(FAMILY)} + '"] [data-tool-command-id="' + ${JSON.stringify(COMMAND)} + '"]');
    const rect = row?.getBoundingClientRect?.() ?? null;
    const hit = rect ? document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2) : null;
    return {
      familyOnRail: Boolean(family),
      familyLabel: family?.getAttribute("aria-label") ?? family?.dataset?.toolFamilyLabel ?? null,
      rowPresent: Boolean(row),
      rowLabel: row?.getAttribute("aria-label") ?? null,
      rowTooltip: row?.getAttribute("title") ?? null,
      disabled: row?.dataset.toolDisabled === "true",
      ownsPoint: Boolean(row && hit && (hit === row || row.contains(hit))),
      rect: rect ? { x: Math.round(rect.left), y: Math.round(rect.top), w: Math.round(rect.width), h: Math.round(rect.height) } : null,
      openDialogs: [...document.querySelectorAll("dialog[open]")].map((node) => node.dataset.desktopDialog ?? "?"),
    };
  })()`);
}

/**
 * Bring a family back onto the rail through the product's own Customize dialog.
 *
 * The CB-36 original asserted the family was listed unchecked, which is true of a first-run rail and false of
 * a session that already showed it - and this walk re-logs in as a second persona, so it needs to know which
 * of the two it is looking at instead of assuming the first. The returned record is what the artifact says.
 */
async function showFamily(page, familyId) {
  const before = await page.evaluate(`Boolean(document.querySelector('[data-tool-family="' + ${JSON.stringify(familyId)} + '"]'))`);
  if (before) return { family: familyId, alreadyOnRail: true, ticked: false, menu: null, presses: [] };
  await page.evaluate(`(() => { document.querySelectorAll(".cp-tool-menu").forEach((menu) => menu.remove()); return true; })()`);
  // The Customize button is the last child of the rail's own scroller (workspace-toolbar-view.ts:179-182), so
  // with the toolbars the walk has already revealed it sits below the fold on the runner's viewport. realClick
  // dispatches at raw coordinates with no scroll and no hit-test (preview-e2e.mjs:5358-5381), and a press below
  // the fold simply lands on nothing - which is why dictionary-codes-v26.mjs:475-483 scrolls first. The census
  // here is the measured version of that fix: it records the rect and proves the button owned its own point
  // instead of trusting that it did, so the artifact says where the press went even on a green run.
  const button = '[data-tool-rail="right"] [data-tool-rail-menu]';
  const menu = await page.evaluate(`(() => {
    const b = document.querySelector(${JSON.stringify(button)});
    if (!b) return { present: false };
    b.scrollIntoView({ block: "center", inline: "nearest" });
    const r = b.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return {
      present: true,
      ownsPoint: Boolean(hit && (hit === b || b.contains(hit))),
      rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
      viewport: { w: window.innerWidth, h: window.innerHeight },
    };
  })()`);
  assert(menu.present, "the right rail exposes no Customize button");
  assert(menu.ownsPoint, `the rail's Customize button does not own its press point: ${JSON.stringify(menu)}`);
  // Retried, and the retry is measured rather than assumed away, for the reason openGlobalWindow below spells
  // out for the rail row: the rail is replaced wholesale by every renderApp pass, and scenario 04 calls this
  // straight after a project switch, so a press that lands while the workspace is still settling belongs to a
  // node the next render throws away. The local rehearsal lost that press at 04 (WAIT_TIMEOUT: rail
  // customization menu) where the CI runner's landed, and an unretried press turns the race into a red walk
  // with five scenarios unmeasured. The attempt list rides into the artifact, so a green run that needed a
  // retry stays distinguishable from one that did not - the same rule dictionary-codes-v26.mjs:341-388 and
  // openGlobalWindow follow.
  // Scoped to the menu element the press is meant to open (it is appended to document.body,
  // workspace-toolbar-view.ts:563-572), so a leftover node from an earlier leg cannot satisfy the wait.
  const menuUp = `Boolean(document.querySelector('.cp-tool-menu [data-tool-menu-action="open-customize"]'))`;
  const railProbe = `(() => {
    const nodes = [...document.querySelectorAll(${JSON.stringify(button)})];
    const menus = [...document.querySelectorAll(".cp-tool-menu")];
    return {
      rails: document.querySelectorAll('[data-tool-rail="right"]').length,
      buttons: nodes.length,
      connected: nodes.map((b) => b.isConnected),
      expanded: nodes.map((b) => b.getAttribute("aria-expanded") ?? null),
      menus: menus.map((m) => ({ items: m.querySelectorAll("[data-tool-menu-action]").length,
        customize: Boolean(m.querySelector('[data-tool-menu-action="open-customize"]')) })),
      openDialogs: [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset.desktopDialog ?? "?"),
      viewport: { w: window.innerWidth, h: window.innerHeight },
    };
  })()`;
  // Three coordinate presses, then one programmatic click recorded as what it is. The fourth leg exists to
  // separate the two failures this walk can confuse: a press that never reaches the delegated handler (a node
  // the next render throws away) and a handler that is not bound where the press lands. showFamily is a
  // preparation helper, not an assertion, so the artifact naming the method that worked is the honest form of
  // the distinction - and the booked witness is the CI artifact, where only "real" appears.
  const methods = ["real", "real", "real", "dom"];
  const presses = [];
  for (const method of methods) {
    if (presses.at(-1)?.menuUp) break;
    if (method === "real") await page.realClick(button);
    else await page.click(button);
    let up = false;
    try {
      await page.waitFor(menuUp, "rail customization menu", 6000);
      up = true;
    } catch {
      await page.evaluate(`(() => { document.querySelectorAll(".cp-tool-menu").forEach((menu) => menu.remove()); return true; })()`);
      await sleep(700);
    }
    presses.push({ step: "rail-menu", attempt: presses.length + 1, method, pressPoint: menu.rect, menuUp: up,
      ...(up ? {} : await page.evaluate(railProbe)) });
  }
  assert(presses.at(-1).menuUp, `four presses on the rail's Customize button never opened its menu: ${JSON.stringify(presses)}`);
  await page.evaluate(`(() => { const b = document.querySelector('[data-tool-menu-action="open-customize"]'); b?.scrollIntoView({ block: "center" }); return true; })()`);
  await page.realClick('[data-tool-menu-action="open-customize"]');
  await page.waitForSelector("dialog[data-tool-customize-dialog]", "Customize dialog", 8000);
  presses.push({
    step: "open-customize", attempt: 1,
    dialogUp: await page.evaluate(`Boolean(document.querySelector("dialog[data-tool-customize-dialog]"))`),
  });
  const row = `[data-tool-customize-family="${familyId}"] .cp-tool-customize-check`;
  await page.evaluate(`(() => { document.querySelector(${JSON.stringify(`[data-tool-customize-family="${familyId}"]`)})?.scrollIntoView({ block: "center" }); return true; })()`);
  const checked = await page.evaluate(`document.querySelector(${JSON.stringify(row)})?.getAttribute("aria-checked") ?? null`);
  assert(checked === "false", `${familyId} is not listed unchecked in Customize Toolbars: ${checked}`);
  await page.realClick(row);
  await page.waitFor(`Boolean(document.querySelector('[data-tool-family="${familyId}"]'))`, `${familyId} toolbar back on the rail`, 8000);
  await page.evaluate(`(() => { document.querySelector("dialog[data-tool-customize-dialog] [data-tool-customize-close]")?.click(); return true; })()`);
  await sleep(400);
  return { family: familyId, alreadyOnRail: false, ticked: true, menu, presses };
}

/** Scroll a rail row into its own scroller and report whether it owns its press point. */
async function probeRailRow(page) {
  return page.evaluate(`(() => {
    const button = document.querySelector('[data-tool-family="' + ${JSON.stringify(FAMILY)} + '"] [data-tool-command-id="' + ${JSON.stringify(COMMAND)} + '"]');
    if (!button) return { present: false };
    button.scrollIntoView({ block: "center", inline: "nearest" });
    const rect = button.getBoundingClientRect();
    const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
    return {
      present: true,
      ownsPoint: hit === button || button.contains(hit),
      disabled: button.dataset.toolDisabled === "true",
      rect: { x: Math.round(rect.left), y: Math.round(rect.top), w: Math.round(rect.width), h: Math.round(rect.height) },
      // Named rather than inferred: a covered point is a fact about what is standing there, and the walk has
      // to be able to say it after the run.
      covering: hit === button || button.contains(hit) ? null
        : (hit ? hit.tagName.toLowerCase() + "." + String(hit.className).slice(0, 60) + (hit.dataset?.desktopDialog ? "#dialog=" + hit.dataset.desktopDialog : "") : "nothing at that point"),
      openDialogs: [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset.desktopDialog ?? "?"),
      viewport: { w: window.innerWidth, h: window.innerHeight },
    };
  })()`);
}

/**
 * Press the rail row and wait for its window to be open *and read*.
 *
 * Retried three times because the rail row is replaced wholesale by every renderApp pass: a press that lands
 * while the workspace is still settling belongs to a node the next render throws away. The attempt list is
 * carried into the artifact so a green run that needed a retry is distinguishable from one that did not - the
 * same rule dictionary-codes-v26.mjs:341-388 follows.
 */
async function openGlobalWindow(page) {
  const selector = `[data-tool-family="${FAMILY}"] [data-tool-command-id="${COMMAND}"]`;
  const isOpen = `(() => { const d = document.querySelector(${JSON.stringify(DIALOG)}); return Boolean(d && d.open); })()`;
  // A window the previous scenario left open is a modal over the rail: the rail row stops owning its press
  // point because the dialog is standing on it, not because the product moved. Say which dialog, before the
  // settle loop spends six seconds proving the cover does not lift.
  const dialogsUp = `(() => [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset.desktopDialog ?? "?"))()`;
  const noDialogs = await page.evaluate(`document.querySelectorAll("dialog[open]").length === 0`).catch(() => false);
  if (!noDialogs) await sleep(1500);
  const stillUp = await page.evaluate(dialogsUp);
  assert(stillUp.length === 0, `${NAME} was asked to open from the rail while these dialogs are still open: ${JSON.stringify(stillUp)}`);
  const attempts = [];
  let opened = false;
  for (let attempt = 0; attempt < 3 && !opened; attempt += 1) {
    let geo = null;
    for (let settle = 0; settle < 20; settle += 1) {
      geo = await probeRailRow(page);
      if (geo.present && geo.ownsPoint) break;
      await sleep(300);
    }
    assert(geo.present, `the rail row ${COMMAND} is not in the DOM at press time`);
    assert(!geo.disabled, `the rail row ${COMMAND} is disabled at press time: ${JSON.stringify(geo)}`);
    assert(geo.ownsPoint, `the rail row ${COMMAND} never owned its own press point: ${JSON.stringify(geo)}`);
    await page.realClick(selector);
    try {
      await page.waitFor(isOpen, `${NAME} window open`, 6000);
      opened = true;
    } catch {
      opened = false;
    }
    attempts.push({
      attempt: attempt + 1,
      pressPoint: geo.rect,
      windowOpen: opened,
      openDialogs: await page.evaluate(`(() => [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset.desktopDialog ?? "?"))()`),
    });
    if (!opened) await sleep(700);
  }
  assert(opened, `three real presses on ${COMMAND} never opened the ${NAME} window: ${JSON.stringify(attempts)}`);
  const settled = `(() => {
    const d = document.querySelector(${JSON.stringify(DIALOG)});
    if (!d) return false;
    if (d.querySelector("[data-code-dictionary-busy]")) return false;
    if (d.querySelector("[data-code-dictionary-error]")) return true;
    if (d.querySelectorAll("[data-code-row]").length) return true;
    const empty = d.querySelector("[data-code-dictionary-empty]")?.textContent ?? "";
    return !/has not been read/.test(empty);
  })()`;
  await page.waitFor(settled, `${NAME} dictionary read settled`, 25000);
  return { attempts };
}

/** Close the window through its own footer control: a modal dialog blocks the rail behind it. */
async function closeGlobalWindow(page) {
  const open = await page.evaluate(`(() => Boolean(document.querySelector(${JSON.stringify(`${DIALOG}[open]`)})))()`);
  if (!open) return false;
  const selector = `dialog[data-desktop-dialog="${NAME}"] button[data-dialog-cancel]`;
  // Same rule as pressAction: a footer control of a tall window can fall outside the runner's viewport, and an
  // unscrolled realClick would report a window that never closed rather than a press that never arrived.
  const point = await page.evaluate(`(() => {
    const b = document.querySelector(${JSON.stringify(selector)});
    if (!b) return null;
    b.scrollIntoView({ block: "center", inline: "nearest" });
    const r = b.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return {
      ownsPoint: Boolean(hit && (hit === b || b.contains(hit))),
      rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
    };
  })()`);
  assert(point, `the window has no Cancel control: ${JSON.stringify(open)}`);
  assert(point.ownsPoint, `the Cancel control does not own its press point: ${JSON.stringify(point)}`);
  await page.realClick(selector);
  await page.waitFor(`(() => { const d = document.querySelector(${JSON.stringify(DIALOG)}); return !d || !d.open; })()`, `${NAME} window closed`, 10000);
  return true;
}

/** Type with real key events, falling back to a value set, and report which one was used. */
async function typeInto(page, fieldName, value) {
  const selector = `${DIALOG} input[name="${fieldName}"]`;
  await page.settle(selector);
  await page.setInput(selector, "");
  await page.evaluate(`(() => { document.querySelector(${JSON.stringify(selector)})?.focus(); return true; })()`);
  for (const char of value) {
    const letter = /^[A-Za-z]$/.test(char);
    const digit = /^[0-9]$/.test(char);
    const code = letter ? `Key${char.toUpperCase()}` : digit ? `Digit${char}` : "Space";
    const vk = letter ? char.toUpperCase().charCodeAt(0) : digit ? Number(char) : 32;
    await page.cdp.send("Input.dispatchKeyEvent", {
      type: "keyDown", key: char, code, text: char, unmodifiedText: char,
      windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk,
    });
    await page.cdp.send("Input.dispatchKeyEvent", {
      type: "keyUp", key: char, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk,
    });
    await sleep(12);
  }
  await sleep(120);
  const typed = await page.evaluate(`(() => document.querySelector(${JSON.stringify(selector)})?.value ?? null)()`);
  if (typed === value) return { field: fieldName, method: "key-events", value: typed };
  await page.setInput(selector, value);
  const set = await page.evaluate(`(() => document.querySelector(${JSON.stringify(selector)})?.value ?? null)()`);
  assert(set === value, `field ${fieldName} holds ${JSON.stringify(set)} after typing ${JSON.stringify(value)}`);
  return { field: fieldName, method: "value-set-fallback", typed, value: set };
}

/** Press one of the window's two dictionary actions and wait for the window to answer. */
async function pressAction(page, action) {
  const selector = `dialog[data-desktop-dialog="${NAME}"] button[name="codeDictionaryAction"][value="${action}"]`;
  // The scroll-and-hit-test rule the rest of this walk follows (openGlobalWindow, pressModify). The window's
  // action row sits at the foot of a dialog that grows when it has something to say: on the local rehearsal the
  // viewer's refusal band pushed the reload control out from under its own fold, elementFromPoint named a
  // different node, and the press would have gone to that node instead. Centering first makes the geometry the
  // measurement rather than an assumption, and `covering` says who owned the point when it still does not.
  const point = await page.evaluate(`(() => {
    const b = document.querySelector(${JSON.stringify(selector)});
    if (!b) return null;
    b.scrollIntoView({ block: "center", inline: "nearest" });
    const r = b.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    const owns = hit === b || b.contains(hit);
    return {
      ownsPoint: owns,
      disabled: b.disabled === true,
      rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
      covering: owns ? null : (hit ? hit.tagName.toLowerCase() + "." + String(hit.className).slice(0, 60) : "nothing at that point"),
      viewport: { w: window.innerWidth, h: window.innerHeight },
    };
  })()`);
  assert(point, `the window has no ${action} control`);
  assert(!point.disabled, `the ${action} control is disabled at press time (the window is still busy): ${JSON.stringify(point)}`);
  assert(point.ownsPoint, `the ${action} control does not own its press point: ${JSON.stringify(point)}`);
  const before = await windowState(page);
  const wasSaid = bandKey(before);
  await page.realClick(selector);
  let answered = false;
  let waitedMs = 0;
  if (action === "reload") {
    // The reload's answer is a read rather than a sentence, so the window settling is the whole test - the
    // leg's own assert counts the GET it owed, and ADM-004p booked this wait at these words.
    await page.waitFor(`(() => {
      const d = document.querySelector(${JSON.stringify(DIALOG)});
      return Boolean(d) && !d.querySelector("[data-code-dictionary-busy]");
    })()`, `${NAME} window settled after the reload press`, 30000);
    answered = true;
  } else {
    // Measured as a change, not as a presence. Asking only "is there a band" answers a press that never
    // landed as soon as the window is holding a sentence from the leg before it, and the rehearsal found the
    // edit leg reading zero PUTs against a window that had nothing new to say. Sixty half-second samples is
    // the same 30s budget the page-side wait carried, stated where the band is read (HS-029: a wait names
    // its own budget, and HS-030: a witness must not read absence as its verdict).
    for (let tick = 0; tick < 60; tick += 1) {
      const now = await windowState(page);
      if (!now.busy && bandKey(now) !== wasSaid) {
        answered = true;
        break;
      }
      waitedMs += 500;
      await sleep(500);
    }
  }
  const painted = await windowState(page);
  await settleResponses();
  const after = await windowState(page);
  assert(answered, `the ${NAME} window said nothing new to the ${action} press within 30000ms: ${JSON.stringify(bands(painted))}`);
  return { selector, point, waitedMs, before: bands(before), after: bands(after) };
}

/**
 * Press one row's Modify control and wait for the edit block that names that row.
 *
 * Same scroll-and-hit-test rule closeGlobalWindow follows: the control sits in a table that can run below the
 * runner's fold, and a coordinate press that lands on nothing reads as a window that refused to open.
 */
async function pressModify(page, codeId) {
  const selector = `${DIALOG} button[data-code-modify="${codeId}"]`;
  const point = await page.evaluate(`(() => {
    const b = document.querySelector(${JSON.stringify(selector)});
    if (!b) return null;
    b.scrollIntoView({ block: "center", inline: "nearest" });
    const r = b.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return {
      present: true,
      ownsPoint: Boolean(hit && (hit === b || b.contains(hit))),
      disabled: b.disabled === true,
      rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
    };
  })()`);
  assert(point?.present, `the window lists no Modify control for ${codeId}`);
  assert(!point.disabled, "the Modify control is disabled at press time (the window is still busy)");
  assert(point.ownsPoint, `the Modify control does not own its press point: ${JSON.stringify(point)}`);
  await page.realClick(selector);
  await page.waitFor(`(() => {
    const block = document.querySelector(${JSON.stringify(DIALOG)} + " [data-code-dictionary-edit]");
    return Boolean(block && block.dataset.codeEditTarget === ${JSON.stringify(codeId)});
  })()`, `${NAME} edit block for ${codeId}`, 15000);
  return { selector, point };
}

/** The project the served workspace says it is on - read, because the edit legs write to a row path under it. */
const activeProject = (page) => page.evaluate(`document.querySelector(".cp-workspace")?.dataset.project ?? null`);

/** Every mutating request one scenario put on the wire, as the walk recorded it. */
const scenarioWrites = (id) => apiRequests
  .filter((entry) => entry.scenario === id && ["POST", "PUT", "PATCH", "DELETE"].includes(entry.method))
  .map((entry) => `${entry.method} ${pathOf(entry)} ${entry.response?.status ?? entry.status ?? "?"}`);

/** Switch the workspace to another project through the Project menu. */
async function openProject(page, projectId) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="project"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "the Project menu button is missing");
  await page.waitForSelector(".cp-project-table", "project table", 15000);
  await page.waitFor(`document.querySelectorAll("[data-project-row]").length > 0`, "project rows", 20000);
  await sleep(300);
  const opened = await page.evaluate(`(() => {
    const button = document.querySelector('[data-project-open="' + ${JSON.stringify(projectId)} + '"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(opened, `no Open control for ${projectId} in the served project table`);
  await page.waitFor(
    `document.querySelector(".cp-workspace")?.dataset.project === ${JSON.stringify(projectId)}`,
    `project ${projectId} to open`, 60000,
  );
  await settleResponses(9000);
  await sleep(900);
}

/** Spend the current session and sign in as another preview persona, in the same browser. */
async function reloginAs(page, origin, persona) {
  // POST /preview/login answers a signed-in session with the "You are signed in" card rather than the persona
  // forms (src/construction_pm/preview/server.py:845-851), so the session has to be spent first.
  await page.navigate(`${origin}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "signed-in card");
  const logoutStatus = await page.evaluate(
    `fetch("/preview/logout", { method: "POST", credentials: "include", redirect: "manual" }).then((r) => r.status)`,
    { awaitPromise: true },
  );
  assert([0, 200, 302, 303].includes(logoutStatus), `unexpected logout status ${logoutStatus}`);
  await page.navigate(
    `${origin}/preview/login?next=%2Fapp%3Fview%3Dlive`,
    `form.persona button[value="${persona}"]`,
    `${persona} persona card after sign out`,
  );
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('form.persona button[value="' + ${JSON.stringify(persona)} + '"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `the ${persona} persona login button is missing`);
  await page.waitFor(
    `Boolean(document.querySelector('[data-project-id="' + ${JSON.stringify(PROJECT)} + '"]'))`
    + ` || Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`,
    `${persona} being offered the project or landing in it`, 90000,
  );
  const chooser = await page.evaluate(`Boolean(document.querySelector('[data-project-id="' + ${JSON.stringify(PROJECT)} + '"]'))`);
  if (chooser) await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", `${persona} activity rows`, 90000);
  await sleep(1200);
  await pinWorkspaceLanguage(page, "en");
  await page.waitFor(`Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`, `${persona} repainted grid`, 60000);
  await settleResponses(9000);
  // The chooser click above is this walk's only claim to be standing on PROJECT. Read the served
  // workspace rather than trusting the click: a session the preview reopened on the tenant's other project
  // would send the edit legs' PUTs to the other row path, and the write census would book its own edit as a
  // verb probe on another project. Repairing it is the walk's business, not the product's - the row is the
  // tenant's either way - so the recovery is recorded and the fact is asserted.
  const landedOn = await activeProject(page);
  let project = landedOn;
  if (project !== PROJECT) {
    await openProject(page, PROJECT);
    project = await activeProject(page);
  }
  assert(project === PROJECT, `after signing in as ${persona} the served workspace is on ${JSON.stringify(project)}, not ${PROJECT}`);
  return { chooser, project, chooserLandedOn: landedOn, hadToReopen: landedOn !== PROJECT };
}

/**
 * Plant the controls the product does not ship, inside the served window, and report what the census sees.
 *
 * Five marked nodes, one per control Help draws, so the count the scenario asserts is the count that was added.
 */
async function plantMutantControls(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return { planted: false };
    const body = dialog.querySelector(".cp-dialog-body") ?? dialog;
    const row = document.createElement("div");
    row.className = "cp-dialog-buttons";
    row.setAttribute("data-adm004p-mutant-row", "true");
    row.innerHTML = [
      '<button type="button" data-adm004p-mutant="delete">Delete</button>',
      '<button type="button" data-adm004p-mutant="shift">Shift Up</button>',
      '<label data-adm004p-mutant="maxlength">Max Length <input type="text" name="adm004pMaxLength"></label>',
      '<label data-adm004p-mutant="colour">Colour <input type="color" name="adm004pColour"></label>',
      '<select data-adm004p-mutant="scope" name="adm004pScope"><option>Scope</option><option>EPS</option></select>',
    ].join("");
    body.appendChild(row);
    return {
      planted: true,
      nodes: row.querySelectorAll("[data-adm004p-mutant]").length,
      census: {
        colourControls: row.querySelectorAll('[data-adm004p-mutant="colour"]').length,
        colorInputs: row.querySelectorAll('input[type="color"]').length,
        epsOptions: [...row.querySelectorAll("option")].filter((node) => /\\bEPS\\b/i.test(node.textContent ?? "")).length,
      },
    };
  })()`);
}

async function removeMutantControls(page) {
  return page.evaluate(`(() => {
    document.querySelectorAll("[data-adm004p-mutant],[data-adm004p-mutant-row]").forEach((node) => node.remove());
    return document.querySelectorAll("[data-adm004p-mutant],[data-adm004p-mutant-row]").length;
  })()`);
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
      const mutating = ["POST", "PUT", "PATCH", "DELETE"].includes(method);
      if (/^\/preview\/(login|logout)/.test(pathOf({ url: target }))) {
        if (mutating) authRequests.push({ method, url: target, scenario: active });
        return;
      }
      if (!target.includes("/api/")) return;
      const entry = {
        requestId: params.requestId,
        method,
        url: target,
        scenario: active,
        body: params.request?.postData ?? "",
      };
      apiRequests.push(entry);
      if (!mutating) return;
      const path = pathOf(entry);
      if (SESSION_WRITE.test(path)) {
        sessionWrites.push({ method, url: target, scenario: active });
      } else if (path === CODES_PATH_A || path === CODES_PATH_B) {
        codesWrites.push(entry);
      } else if (path === ROW_PATH_A) {
        rowEdits.push(entry);
      } else if (path === ROW_PATH_B) {
        verbProbes.push({ method, url: target, scenario: active });
      } else {
        otherWrites.push(entry);
      }
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const target = params.response?.url ?? "";
      if (!target.includes("/api/")) return;
      if (params.response.status >= 400) apiFailures.push({ url: target, status: params.response.status, scenario: active });
      const request = apiRequests.find((entry) => entry.requestId === params.requestId);
      if (request) request.status = params.response.status;
    });
    page.cdp.on("Network.loadingFinished", async (params) => {
      const request = apiRequests.find((entry) => entry.requestId === params.requestId);
      if (!request || responses.some((entry) => entry.requestId === params.requestId)) return;
      let body = "";
      try {
        body = String((await chrome.cdp.send("Network.getResponseBody", { requestId: params.requestId })).body ?? "");
      } catch {
        body = "";
      }
      let json = null;
      try { json = JSON.parse(body); } catch { json = null; }
      const recordEntry = {
        requestId: params.requestId,
        url: request.url,
        path: pathOf(request),
        method: request.method,
        scenario: request.scenario,
        status: request.status ?? null,
        json,
        length: body.length,
      };
      responses.push(recordEntry);
      request.response = recordEntry;
      if (pathOf(request) === `/api/projects/${PROJECT}/open` || pathOf(request) === `/api/projects/${OTHER}/open`) {
        const context = recordEntry.json?.context ?? null;
        if (context?.tenant_id) {
          scope = {
            tenantId: String(context.tenant_id),
            projectId: String(context.project_id ?? ""),
            revision: context.revision ?? null,
            fromPath: pathOf(request),
          };
        }
      }
    });

    report = {
      contract: "cubi-adm004p-global-activity-codes-v26.v1",
      baseUrl: origin,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      row: "parity register rows 127-135 - the nine Global Activity Code procedures of Help v26 ch. 3 (printed pp. 145-148). ADM-004p booked 127-129 PARTIAL off the create and six GAPs, on a harness with no edit verb and no colour field; ADM-004q put a stored colour behind the Color column and a PUT behind the Modify step, so this nine-scenario walk books 130-133 PARTIAL off the edit it now witnesses and leaves 134-135 GAP on the two verbs the route still has no handler for",
      clauses: [
        "the Dictionaries section is off a first-run rail, the product's own Customize brings it back, and dict.global-codes opens a window that names its caption, its tenant-wide store and the controls it does not draw",
        "the window's empty state is a scope filter over rows that exist: a project-scope activity code planted on the same route is listed by the wire and not by the window",
        "Add issues exactly one POST whose body carries the tenant key and GLOBAL, and whose answer names the catalogue's sentinel project at the catalogue's fixed revision",
        "the same window on the tenant's other preview project lists that row with no write sent from there, and the row's own scope still names neither project",
        "before any Modify press the window draws no Max Length, no Scope picker, no EPS option, no Shift Up/Down and no Delete - a planted set of the same five controls is counted by the same census, and the planted colour input is counted as a delta because ADM-004q shipped one of its own - while PATCH and DELETE on the row path are refused by the route with 404 ROUTE_NOT_FOUND",
        "a viewer session pressing the same Add is refused by the served gate, the window renders the served code instead of a success notice, and a reload proves the refused row was never stored",
        "the Color column paints the hex the route holds, one Store changes press sends exactly one PUT carrying the whole row, and the re-read, a Reload, the wire and the tenant's other project all report the painted colour",
        "the edit block offers no field for a subject area or a scope, the name comes back renamed, and a PUT that moves the row between windows answers 409 IMMUTABLE_CODE_IDENTITY and changes nothing on the reload",
        "a viewer's edit is refused where the client can predict it (a half-filled Add row, a repeated value id) without reaching the wire, and 403 where only the route knows; the served privilege refusal is what disables the colour inputs and turns the note into the matrix sentence",
      ],
      projects: { primary: PROJECT, other: OTHER },
      command: { family: FAMILY, id: COMMAND, action: "dialog.global-codes" },
      derived: {
        sentinel: SERVER_CONSTANTS.sentinel,
        sentinelRevision: SERVER_CONSTANTS.revision,
        globalScopeKind: SERVER_CONSTANTS.globalScopeKind,
        contractVersion: CONTRACT,
        railFirstRun: RAIL_FIRST_RUN,
        windowCopyLengths: {
          title: WINDOW_WORDS.title.length,
          limits: WINDOW_WORDS.limits.length,
          scopeNote: WINDOW_WORDS.scopeNote.length,
        },
      },
      paths: {
        codesPrimary: CODES_PATH_A,
        codesOther: CODES_PATH_B,
        rowEdit: ROW_PATH_A,
        rowProbe: ROW_PATH_B,
      },
      markers: {
        codeId: CODE_ID, codeName: CODE_NAME, valueId: VALUE_ID, valueText: VALUE_TEXT, plantId: PLANT_ID,
        refusedId: REFUSED_ID, editedName: EDITED_NAME, paintColour: PAINT_COLOUR, defaultColour: CODE_DEFAULT_COLOUR,
      },
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      apiRequests: apiRequests.map((entry) => ({
        method: entry.method, url: entry.url, scenario: entry.scenario, status: entry.status ?? null,
        body: entry.body ? String(entry.body).slice(0, 400) : "",
      })),
      codesWrites: codesPosts(),
      rowEdits: rowEditRecords(),
      verbProbes: [],
      sessionWrites,
      authRequests,
      otherWrites: otherWrites.map((entry) => ({ method: entry.method, url: entry.url, scenario: entry.scenario })),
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
    await settleResponses(12000);
    const baselineStorage = await storageScan(page);
    assert(baselineStorage.markerHits.length === 0,
      `the browser already caches dictionary rows: ${JSON.stringify(baselineStorage.markerHits.map((entry) => `${entry.kind}/${entry.key}`))}`);
    assert(scope?.tenantId, `the walk never read a tenant from the served /open response: ${JSON.stringify(scope)}`);
    assert(scope.tenantId !== PROJECT && scope.tenantId !== OTHER,
      `the served session scope names a project where it should name a tenant: ${JSON.stringify(scope)}`);

    const beforeAnyWrite = await codesReader(page, CODES_PATH_A);
    assert(beforeAnyWrite.status === 200 && Array.isArray(beforeAnyWrite.codes),
      `the dictionary read is not the served list contract: ${JSON.stringify(beforeAnyWrite).slice(0, 200)}`);
    assert(beforeAnyWrite.contract === CONTRACT, `the route answered ${beforeAnyWrite.contract}, the client reads ${CONTRACT}`);
    assert(!beforeAnyWrite.codes.some((entry) => entry.id === CODE_ID || entry.id === PLANT_ID || entry.id === REFUSED_ID),
      "a marker row this walk means to create is already stored, so the create legs would prove nothing");

    await scenario("01", "the rail brings the Dictionaries section back and the command opens its own window", async () => {
      assert(RAIL_FIRST_RUN.familyDefaultVisible === false,
        "the registry now paints the Dictionaries family by default, so the first-run claim below measures a different product");
      const firstRun = await railCensus(page);
      assert(firstRun.familyOnRail === false,
        `the Dictionaries family is on a first-run rail although the registry hides it: ${JSON.stringify(firstRun)}`);
      assert(firstRun.rowPresent === false, `the command row exists with no family to hold it: ${JSON.stringify(firstRun)}`);
      const shown = await showFamily(page, FAMILY);
      assert(shown.ticked, "the family appeared on the rail without the Customize tick this walk made");
      const after = await railCensus(page);
      assert(after.familyOnRail === true, "the product's own Customize did not bring the family back");
      assert(after.rowPresent === true, `the Dictionaries toolbar has no ${COMMAND} row after Customize: ${JSON.stringify(after)}`);
      // Registry coordinate: workspace-toolbar-registry.ts's "dictionaries" family is labelled "Dictionaries"
      // in English, and the rail paints that label as the group's accessible name.
      assert(after.familyLabel === "Dictionaries", `the revealed toolbar is labelled ${JSON.stringify(after.familyLabel)}`);
      assert(after.rowLabel === "Global Activity Codes", `the rail row is labelled ${JSON.stringify(after.rowLabel)}`);
      assert(RAIL_FIRST_RUN.commandHidden === false,
        "the generated Help first-run list now hides dict.global-codes, which contradicts the register's default_visible=yes");
      const opened = await openGlobalWindow(page);
      const state = await windowState(page);
      assert(state.open === true, "the window is not open after the rail press");
      assert(state.heading === "Global Activity Codes", `the caption is ${JSON.stringify(state.heading)}`);
      // The caption, the scope sentence and the limits sentence are the word record this walk derived from the
      // module, not substrings remembered from it: a rewrite that drops the tenant claim while keeping a few
      // familiar words would pass the hardcoded pins below and must not pass these.
      assert(state.heading === WINDOW_WORDS.title,
        `the window's caption (${JSON.stringify(state.heading)}) is not the word record's title (${JSON.stringify(WINDOW_WORDS.title)})`);
      assert(state.scopeNote === WINDOW_WORDS.scopeNote,
        `the rendered scope sentence is not the module's: ${JSON.stringify(state.scopeNote.slice(0, 160))}`);
      assert(state.limits === WINDOW_WORDS.limits,
        `the rendered limits sentence is not the module's: ${JSON.stringify(state.limits.slice(0, 160))}`);
      assert(state.locale === "en", `the window is painted in ${state.locale}`);
      // The window writes the activity tree, and the hidden field is how the client names it (ADM-004p §2).
      assert(state.area === "ACTIVITY", `the window's subject area is ${JSON.stringify(state.area)}, not the activity tree Help's section defines`);
      assert(state.scopeNote.includes("stored once for the tenant"),
        `the scope sentence is missing or rewritten: ${JSON.stringify(state.scopeNote.slice(0, 160))}`);
      assert(state.scopeNote.includes("sentinel"), "the scope sentence no longer points at the catalogue's sentinel");
      assert(state.limits.includes("Colour column") && state.limits.includes("Max Length")
        && state.limits.includes("Shift Up/Down") && state.limits.includes("delete procedures"),
        `the limits sentence stops naming Help's controls: ${JSON.stringify(state.limits.slice(0, 200))}`);
      // ADM-004q rewrote this sentence to name the verb it shipped, so the window's own words are now part of
      // what the walk pins: a PUT the product would not honour must not be advertised in its caption block.
      assert(state.limits.includes("PUT /p6/codes/<code_id>"),
        `the limits sentence no longer names the edit verb this unit ships: ${JSON.stringify(state.limits.slice(0, 240))}`);
      assert(state.limits.includes("stay open in the parity register"),
        `the limits sentence no longer books the open rows this walk exists to measure: ${JSON.stringify(state.limits.slice(-160))}`);
      assert(state.hierarchy.includes("Help p. 72"),
        `the hierarchy note no longer cites the separator page: ${JSON.stringify(state.hierarchy.slice(0, 120))}`);
      assert(state.empty.includes("this tenant's global catalogue"),
        `the empty state names the wrong store: ${JSON.stringify(state.empty.slice(0, 160))}`);
      assert(state.rows.length === 0, `the tenant catalogue is not empty on a fresh preview: ${JSON.stringify(state.rows)}`);
      const writes = codesWrites.filter((entry) => entry.scenario === "01");
      assert(writes.length === 0, `opening the window wrote to the dictionary: ${JSON.stringify(writes.map((entry) => pathOf(entry)))}`);
      await capture(page, "01-global-codes-window-first-run");
      return {
        firstRunRail: firstRun,
        customizePress: shown.menu,
        afterCustomize: after,
        heading: state.heading,
        subjectArea: state.area,
        scopeNote: state.scopeNote.slice(0, 200),
        limitsNote: state.limits.slice(0, 200),
        emptyState: state.empty.slice(0, 160),
        rows: state.rows.length,
        pressesToOpen: opened.attempts,
      };
    });

    await scenario("02", "the empty state is a scope filter over rows that exist, not an unread dictionary", async () => {
      // The control write: same route, same session, same body shape - except the scope label. Without it the
      // next claim would be "the window shows nothing", which an unread dictionary satisfies just as well.
      const planted = await inPageRequest(page, "POST", CODES_PATH_A, {
        code_id: PLANT_ID,
        name: "Adm004p Project-Scope Control Row",
        subject_area: "ACTIVITY",
        scope_kind: "PROJECT",
        scope_key: PROJECT,
        values: [{ value_id: "PLANTV", value: "PlantedValue", description: null }],
      });
      assert(planted.status === 200, `the project-scope control write was refused: ${JSON.stringify(planted).slice(0, 240)}`);
      assert(planted.json?.scope?.project_id === PROJECT,
        `a PROJECT row was filed outside the opened project: ${JSON.stringify(planted.json?.scope)}`);
      await settleResponses();
      const wire = await codesReader(page, CODES_PATH_A);
      const projectRows = wire.codes.filter((entry) => entry.scopeKind === "PROJECT" && entry.area === "ACTIVITY");
      const globalRows = wire.codes.filter((entry) => entry.scopeKind === SERVER_CONSTANTS.globalScopeKind);
      assert(projectRows.some((entry) => entry.id === PLANT_ID),
        `the planted project-scope activity row is not on the wire: ${JSON.stringify(wire.codes.map((entry) => `${entry.id}/${entry.scopeKind}`))}`);
      assert(globalRows.length === 0, `the tenant catalogue already holds rows: ${JSON.stringify(globalRows.map((entry) => entry.id))}`);
      const readsBefore = requestsTo(CODES_PATH_A, "GET").length;
      const postsBefore = requestsTo(CODES_PATH_A, "POST").length;
      const press = await pressAction(page, "reload");
      const readsAfter = requestsTo(CODES_PATH_A, "GET").length;
      const postsAfter = requestsTo(CODES_PATH_A, "POST").length;
      assert(readsAfter === readsBefore + 1,
        `Reload issued ${readsAfter - readsBefore} dictionary reads; the window owes exactly one`);
      assert(postsAfter === postsBefore, "the Reload press sent a create");
      const state = await windowState(page);
      assert(state.rows.length === 0, `the Global window listed project-scope rows: ${JSON.stringify(state.rows.map((row) => row.id))}`);
      assert(state.empty.includes("this tenant's global catalogue"),
        `the window fell back to the unread sentence instead of the filtered empty one: ${JSON.stringify(state.empty.slice(0, 140))}`);
      assert(state.busy === false, "the window is still busy after the reload settled");
      await capture(page, "02-filtered-empty-while-wire-holds-rows");
      return {
        planted: { id: PLANT_ID, status: planted.status, filedAt: planted.json?.scope?.project_id ?? null },
        wireProjectActivityRows: projectRows.map((entry) => `${entry.id}@${entry.scopeKey}`),
        wireGlobalRows: globalRows.length,
        dictionaryReads: readsAfter - readsBefore,
        dictionaryWritesFromReload: postsAfter - postsBefore,
        windowRows: state.rows.length,
        reloadButton: press.point,
      };
    });

    await scenario("03", "Add writes the tenant catalogue once, and the row appears only on the read-back", async () => {
      const typed = [
        await typeInto(page, "codeId", CODE_ID),
        await typeInto(page, "name", CODE_NAME),
        await typeInto(page, "valueId", VALUE_ID),
        await typeInto(page, "value", VALUE_TEXT),
      ];
      await typeInto(page, "description", "Witnessed by adm004p-global-activity-codes-v26");
      const postsBefore = requestsTo(CODES_PATH_A, "POST").length;
      const readsBefore = requestsTo(CODES_PATH_A, "GET").length;
      await pressAction(page, "create");
      const postsAfter = requestsTo(CODES_PATH_A, "POST").length;
      const readsAfter = requestsTo(CODES_PATH_A, "GET").length;
      assert(postsAfter === postsBefore + 1,
        `one Add press issued ${postsAfter - postsBefore} POSTs; the unit claims exactly one`);
      assert(readsAfter === readsBefore + 1,
        `the create was followed by ${readsAfter - readsBefore} dictionary reads; the window is supposed to re-read once`);
      const post = codesWrites.filter((entry) => pathOf(entry) === CODES_PATH_A && entry.body.includes(CODE_ID)).at(-1);
      assert(post, "the create POST never reached the wire");
      const body = JSON.parse(post.body || "{}");
      assert(body.scope_kind === SERVER_CONSTANTS.globalScopeKind,
        `the browser sent scope_kind ${JSON.stringify(body.scope_kind)}: the window is not writing a tenant-wide row`);
      assert(body.scope_key === scope.tenantId,
        `the browser sent scope_key ${JSON.stringify(body.scope_key)}; the tenant this session was opened under is ${scope.tenantId}`);
      assert(body.scope_key !== PROJECT && body.scope_key !== OTHER,
        "the create is filed against a project id, which is the D-731 defect this unit closes");
      assert(body.subject_area === "ACTIVITY", `the create carries subject_area ${JSON.stringify(body.subject_area)}`);
      assert(body.code_id === CODE_ID && Array.isArray(body.values) && body.values[0]?.value_id === VALUE_ID,
        `the create body is not the typed draft: ${JSON.stringify(body).slice(0, 240)}`);
      const answer = post.response?.json ?? null;
      assert(post.response?.status === 200, `the create answered ${post.response?.status}: ${JSON.stringify(answer).slice(0, 200)}`);
      assert(answer?.scope?.project_id === SERVER_CONSTANTS.sentinel,
        `the route filed the row at ${JSON.stringify(answer?.scope?.project_id)}, not the catalogue sentinel ${SERVER_CONSTANTS.sentinel}`);
      assert(answer?.scope?.project_revision === SERVER_CONSTANTS.revision,
        `the catalogue row carries revision ${answer?.scope?.project_revision}, not the fixed ${SERVER_CONSTANTS.revision}`);
      assert(answer?.scope?.tenant_id === scope.tenantId, `the answer names tenant ${JSON.stringify(answer?.scope?.tenant_id)}`);
      assert(answer?.code?.scope_kind === SERVER_CONSTANTS.globalScopeKind && answer?.code?.scope_key === scope.tenantId,
        `the stored label is ${answer?.code?.scope_kind}/${JSON.stringify(answer?.code?.scope_key)}`);
      const state = await windowState(page);
      assert(state.notice.includes(CODE_ID), `the window does not report the stored id: ${JSON.stringify(state.notice.slice(0, 160))}`);
      assert(state.error === "" && state.refusal === "",
        `the create also reported a problem: ${JSON.stringify({ error: state.error, refusal: state.refusal })}`);
      assert(state.rows.length === 1 && state.rows[0].id === CODE_ID,
        `the read-back table is not the one stored row: ${JSON.stringify(state.rows.map((row) => row.id))}`);
      assert(state.rows[0].cells.join(" |").includes(SERVER_CONSTANTS.globalScopeKind),
        `the row's scope cell does not say GLOBAL: ${JSON.stringify(state.rows[0].cells)}`);
      assert(state.rows[0].values.includes(VALUE_ID), `the stored value is not on the row: ${JSON.stringify(state.rows[0])}`);
      const wire = await codesReader(page, CODES_PATH_A);
      const globalRow = wire.codes.find((entry) => entry.id === CODE_ID);
      assert(globalRow?.rowProject === SERVER_CONSTANTS.sentinel,
        `the list hands the window row scope ${JSON.stringify(globalRow?.rowProject)}`);
      assert(globalRow?.rowRevision === SERVER_CONSTANTS.revision,
        `the list hands the catalogue row at revision ${globalRow?.rowRevision}`);
      // The row is on screen because the re-read served it: neither storage holds any of this walk's markers,
      // so no cached copy could have produced the list the clause claims came from the route.
      const storage = await storageScan(page);
      assert(storage.markerHits.length === 0,
        `the window cached the created row: ${JSON.stringify(storage.markerHits.map((entry) => `${entry.kind}/${entry.key}:${entry.hits.join(",")}`))}`);
      await capture(page, "03-tenant-scoped-create-read-back");
      return {
        typed,
        posts: postsAfter - postsBefore,
        reads: readsAfter - readsBefore,
        sentBody: { scope_kind: body.scope_kind, scope_key: body.scope_key, subject_area: body.subject_area },
        answeredScope: answer?.scope ?? null,
        notice: state.notice.slice(0, 160),
        rowCells: state.rows[0]?.cells ?? null,
        wireRow: globalRow ?? null,
        storageKeys: storage.keys,
        storageMarkerHits: storage.markerHits.length,
      };
    });

    await scenario("04", "the tenant's other project reads the same row back, and writes nothing to get it", async () => {
      await closeGlobalWindow(page);
      const writesBefore = codesWrites.length;
      const probesBefore = verbProbes.length;
      await openProject(page, OTHER);
      const shown = await showFamily(page, FAMILY);
      const opened = await openGlobalWindow(page);
      const state = await windowState(page);
      const reads = requestsTo(CODES_PATH_B, "GET").length;
      const writesFromOther = codesWrites.filter((entry) => pathOf(entry) === CODES_PATH_B);
      assert(state.open === true, `the window did not open on ${OTHER}`);
      assert(reads >= 1, `the window never read ${OTHER}'s dictionary`);
      assert(writesFromOther.length === 0,
        `opening the catalogue on ${OTHER} wrote: ${JSON.stringify(writesFromOther.map((entry) => entry.method))}`);
      assert(codesWrites.length === writesBefore, "a dictionary write happened while switching projects");
      assert(verbProbes.length === probesBefore, "a row verb was probed outside scenario 05");
      const row = state.rows.find((entry) => entry.id === CODE_ID);
      assert(state.rows.some((entry) => entry.id === CODE_ID),
        `the tenant row is not listed by ${OTHER}: ${JSON.stringify(state.rows.map((entry) => entry.id))}`);
      assert(!state.rows.some((entry) => entry.id === PLANT_ID),
        `the project-scope control row leaked into the Global window on ${OTHER}`);
      assert(row.cells.join(" |").includes(SERVER_CONSTANTS.globalScopeKind), `the row's scope cell: ${JSON.stringify(row.cells)}`);
      const wire = await codesReader(page, CODES_PATH_B);
      const fromOther = wire.codes.find((entry) => entry.id === CODE_ID);
      assert(fromOther, `${OTHER}'s dictionary does not carry the row the window just listed`);
      assert(fromOther.rowProject === SERVER_CONSTANTS.sentinel,
        `read from ${OTHER}, the row's own scope names ${JSON.stringify(fromOther.rowProject)}`);
      assert(fromOther.rowProject !== OTHER && fromOther.rowProject !== PROJECT,
        "the catalogue row is filed against one of the two projects, which is the tenancy defect");
      assert(fromOther.rowTenant === scope.tenantId, `the row belongs to tenant ${JSON.stringify(fromOther.rowTenant)}`);
      assert(fromOther.scopeKey === scope.tenantId, `the stored scope_key is ${JSON.stringify(fromOther.scopeKey)}`);
      await capture(page, "04-same-row-from-the-other-project");
      return {
        familyOnOtherProject: shown,
        pressesToOpen: opened.attempts,
        otherProjectReads: reads,
        otherProjectWrites: writesFromOther.length,
        windowRows: state.rows.map((entry) => entry.id),
        rowFromOther: fromOther,
        rowCells: row.cells,
      };
    });

    await scenario("05", "what this contract still cannot store, a planted set the census can see, and the two verbs with no route", async () => {
      const clean = await windowState(page);
      // The controls with neither a column nor a route behind them. ADM-004p's version of this list also named
      // the colour controls and any edit affordance, and q made both of those false: the create form carries a
      // Colour input, the list carries a Color column, and a Modify press opens the edit block. They are
      // measured below as *present* instead, because an absence census that quietly keeps reporting a control
      // the product now ships is the failure mode this harness was built to avoid.
      const absent = {
        maxLengthControls: clean.maxLengthControls,
        editControls: clean.editControls,
        deleteControls: clean.deleteControls,
        shiftControls: clean.shiftControls,
        scopePicker: clean.scopePicker,
        epsOptions: clean.epsOptions,
      };
      assert(Object.values(absent).every((count) => count === 0),
        `the window draws a control this contract cannot store: ${JSON.stringify(absent)}`);
      // q's two ships, counted in the same leg that says nothing is drawn before Modify is pressed. The edit
      // block is the one control that must NOT be here yet: it opens on a press, as Help's Modify step does.
      const shipped = {
        colourChips: clean.colourChips,
        modifyControls: clean.modifyControls,
        editBlocks: clean.editBlocks,
        colourControls: clean.colourControls,
        colorInputs: clean.colorInputs,
        rows: clean.rows.length,
      };
      assert(shipped.editBlocks === 0, `an edit block is open before any Modify press: ${JSON.stringify(shipped)}`);
      assert(shipped.colourChips === shipped.rows && shipped.modifyControls === shipped.rows && shipped.rows >= 1,
        `the Color column and the Modify control are not one per stored row: ${JSON.stringify(shipped)}`);
      assert(shipped.colourControls >= 1 && shipped.colorInputs >= 1,
        `the create form no longer offers the colour this contract stores: ${JSON.stringify(shipped)}`);
      assert(clean.rows.every((row) => row.modifyFor === row.id && row.colourFor.length === row.values.length
        && row.colours.every((hex) => /^#[0-9A-F]{6}$/.test(hex))),
        `a chip or a Modify control names the wrong row: ${JSON.stringify(clean.rows)}`);
      assert(clean.mutantCount === 0, "a planted mutant from an earlier leg is still in the served window");
      // The same instrument, aimed at controls the product does not ship. Without this half the census above
      // is a probe that cannot see anything, and an absence claim from it is worth nothing. Counted as deltas
      // because ADM-004q moved the baseline the planted colour input used to be compared against.
      const planted = await plantMutantControls(page);
      assert(planted.planted && planted.nodes === 5, `the mutant did not plant five controls: ${JSON.stringify(planted)}`);
      const sighted = await windowState(page);
      const deltas = {
        colourControls: sighted.colourControls - clean.colourControls,
        maxLengthControls: sighted.maxLengthControls - clean.maxLengthControls,
        deleteControls: sighted.deleteControls - clean.deleteControls,
        shiftControls: sighted.shiftControls - clean.shiftControls,
        scopePicker: sighted.scopePicker - clean.scopePicker,
        colorInputs: sighted.colorInputs - clean.colorInputs,
        epsOptions: sighted.epsOptions - clean.epsOptions,
      };
      assert(Object.values(deltas).every((count) => count === 1),
        `the census cannot see a planted control set: ${JSON.stringify(deltas)}`);
      // The planted-marker count is not a delta: five controls carry five markers, so it reads 5 against a
      // clean window. It sat inside the every-===-1 set above on the first draft of this leg, which is what
      // aborted the walk at 05 on run 52215418973 (verdict RED, 4 pass / 5 fail) and left 06-09 unmeasured.
      assert(sighted.mutantCount === planted.nodes,
        `the census missed the planted markers: ${sighted.mutantCount} against ${planted.nodes}`);
      const removed = await removeMutantControls(page);
      assert(removed === 0, `the mutant survived its own removal: ${removed}`);
      const after = await windowState(page);
      assert(after.mutantCount === 0 && after.deleteControls === 0 && after.colorInputs === clean.colorInputs
        && after.colourChips === clean.colourChips,
        `the window still carries the planted controls: ${JSON.stringify({
          mutant: after.mutantCount, delete: after.deleteControls, colorInputs: after.colorInputs,
          painted: clean.colorInputs, chips: after.colourChips, chipsBefore: clean.colourChips,
        })}`);
      // The two verbs Help's delete procedures use, asked of the route directly. Two refusals, claimed at the
      // end. PUT is no longer one of them: ADM-004q put a handler behind it, and a probe here would edit the
      // shared catalogue to prove a sentence scenarios 07-09 already witness through the window.
      const verbs = [];
      for (const method of ["PATCH", "DELETE"]) {
        const answer = await inPageRequest(page, method, ROW_PATH_B, { name: "Adm004q Verb Probe" });
        verbs.push({ method, status: answer.status, code: answer.code });
        assert(answer.status === 404, `the served route answered ${method} on the row path with ${answer.status}: ${JSON.stringify(answer).slice(0, 200)}`);
        assert(answer.code === "ROUTE_NOT_FOUND",
          `${method} ${ROW_PATH_B} answered ${JSON.stringify(answer.code)}; rows 134-135 stay GAP only while no route exists`);
      }
      assert(verbProbes.length === 2, `the walk counts ${verbProbes.length} row-verb probes, not the two it can name`);
      assert(verbProbes.every((entry) => entry.scenario === "05"), "a row-verb probe was issued outside this scenario");
      const stillThere = await windowState(page);
      assert(stillThere.rows.some((entry) => entry.id === CODE_ID),
        "the DELETE probe removed the row: the catalogue is not read-only after all");
      await capture(page, "05-absent-controls-and-two-404-verbs");
      return {
        absentControls: absent,
        shippedByQ: shipped,
        rowAttribution: clean.rows.map((row) => `${row.id}:${row.colourFor.join("+")}=${row.colours.join(",")}:modify=${row.modifyFor}`),
        mutant: { ...planted, counted: deltas },
        verbs,
        rowStillListed: stillThere.rows.map((entry) => entry.id),
      };
    });

    await scenario("06", "a viewer session is refused by the served gate and the window says so in its own words", async () => {
      const relogin = await reloginAs(page, origin, "viewer");
      const shown = await showFamily(page, FAMILY);
      const census = await railCensus(page);
      assert(census.rowPresent === true,
        `a viewer session holds no ${COMMAND} rail row: ${JSON.stringify(census)}`);
      assert(census.disabled === false, `the client disables the Global write row for a viewer, so the served gate was never reached: ${JSON.stringify(census)}`);
      const opened = await openGlobalWindow(page);
      const before = await windowState(page);
      assert(before.rows.some((entry) => entry.id === CODE_ID),
        `the viewer's read lost the tenant row: ${JSON.stringify(before.rows.map((row) => row.id))}`);
      await typeInto(page, "codeId", REFUSED_ID);
      await typeInto(page, "name", "Adm004p Viewer Refused Row");
      await typeInto(page, "valueId", "VIEWV");
      await typeInto(page, "value", "ViewerValue");
      const postsBefore = requestsTo(CODES_PATH_A, "POST").length;
      await pressAction(page, "create");
      const postsAfter = requestsTo(CODES_PATH_A, "POST").length;
      assert(postsAfter === postsBefore + 1, `the viewer press issued ${postsAfter - postsBefore} POSTs`);
      const refused = codesWrites.filter((entry) => entry.body.includes(REFUSED_ID)).at(-1);
      assert(refused, "the viewer's create never reached the wire, so the refusal below is not the route's");
      assert(refused.body.includes(SERVER_CONSTANTS.globalScopeKind) && refused.body.includes(scope.tenantId),
        `the refused body was not a tenant-wide write: ${refused.body.slice(0, 200)}`);
      const answer = refused.response ?? null;
      assert(answer?.status === 403, `the served answer was ${answer?.status}, not 403: ${JSON.stringify(answer).slice(0, 200)}`);
      const servedCode = String(answer.json?.code ?? "");
      assert(/AUTHORIZATION|PRIVILEGE/.test(servedCode),
        `the refusal does not name an authorization code: ${JSON.stringify(answer.json).slice(0, 220)}`);
      // Which box refused is recorded here, from the served payload, and the noise claim at the end of the run
      // quotes it. ADM-004o's D-723 lesson: a claim written before the walk ran is a claim about a state the
      // walk may never have produced - the viewer's refusal is a privilege box only if the payload says so.
      report.viewerRefusal = {
        status: answer.status,
        code: servedCode,
        messageKey: answer.json?.message_key ?? null,
        privilege: answer.json?.details?.privilege ?? null,
        helpPage: answer.json?.details?.help_page ?? null,
      };
      const after = await windowState(page);
      // The window's refusal is the shipped module's own sentence for this exact served code, compared in full.
      // A substring test would pass on any error paragraph, and demanding the raw code would fail for the two
      // mapped denial sentences, which name the fix rather than the code (workspace-code-dictionary.ts:431, :438).
      const mapped = mappedDictionaryError(servedCode);
      assert(after.error === mapped,
        `the window's ${servedCode} sentence is not the module's: ${JSON.stringify({ rendered: after.error.slice(0, 160), expected: mapped.slice(0, 160) })}`);
      assert(mapped === after.error && (mapped.includes(servedCode) || mapped.includes("Global Activity Codes")
        || mapped.includes("role may read the dictionary")),
        `the refusal sentence says nothing about the write it refused: ${JSON.stringify({ code: servedCode, sentence: mapped.slice(0, 200) })}`);
      assert(after.notice === "", `the window reported a success beside the refusal: ${JSON.stringify(after.notice.slice(0, 160))}`);
      assert(after.refusal === "", "the window painted a client-side refusal for a request the server answered");
      assert(!after.rows.some((entry) => entry.id === REFUSED_ID),
        "the refused row is listed, which means the window wrote it into its own state");
      // The read-back that settles it: ask the served route again, in the viewer's own session.
      const wire = await codesReader(page, CODES_PATH_A);
      assert(!wire.codes.some((entry) => entry.id === REFUSED_ID),
        `the refused write is on the server after all: ${JSON.stringify(wire.codes.map((entry) => entry.id))}`);
      assert(wire.codes.some((entry) => entry.id === CODE_ID),
        "the viewer's read lost the tenant row the admin stored");
      await pressAction(page, "reload");
      const reloaded = await windowState(page);
      assert(reloaded.rows.some((entry) => entry.id === CODE_ID) && !reloaded.rows.some((entry) => entry.id === REFUSED_ID),
        `the reload lists ${JSON.stringify(reloaded.rows.map((row) => row.id))}`);
      assert(reloaded.error === "", "the reload kept the refusal sentence up");
      // Neither storage carries a marker either: the viewer's window read the tenant catalogue from the service,
      // so the row it lists is not a copy the admin's session left behind in this Chromium profile.
      const storage = await storageScan(page);
      assert(storage.markerHits.length === 0,
        `the viewer's session cached dictionary markers: ${JSON.stringify(storage.markerHits.map((entry) => `${entry.kind}/${entry.key}`))}`);
      await capture(page, "06-viewer-refusal-rendered-and-read-back");

      const totalPosts = codesWrites.filter((entry) => entry.method === "POST").length;
      const acceptedPosts = codesWrites.filter((entry) => entry.response?.status === 200).length;
      const refusedPosts = codesWrites.filter((entry) => entry.response?.status === 403).length;
      // The census this walk signs for: three dictionary POSTs (planted control row, one tenant write, one
      // refused viewer write), three row-verb probes, and nothing else that changes the server.
      assert(totalPosts === 3, `the walk made ${totalPosts} dictionary POSTs, not the three it can name`);
      assert(acceptedPosts === 2 && refusedPosts === 1,
        `the POSTs split ${acceptedPosts} accepted / ${refusedPosts} refused; the walk claims 2 / 1`);
      assert(codesWrites.filter((entry) => pathOf(entry) === CODES_PATH_B).length === 0,
        `the tenant claim in scenario 04 was bought with a write to ${OTHER}`);
      await closeGlobalWindow(page);
      return {
        viewerRailRow: census,
        relogin,
        familyOnViewerSession: shown,
        pressesToOpen: opened.attempts,
        servedStatus: answer.status,
        servedCode,
        refusalSentenceOwnsCode: mapped.includes(servedCode),
        renderedError: after.error.slice(0, 220),
        rowsBefore: before.rows.map((entry) => entry.id),
        rowsAfter: after.rows.map((entry) => entry.id),
        rowsReloaded: reloaded.rows.map((entry) => entry.id),
        dictionaryPosts: totalPosts,
        acceptedPosts,
        refusedPosts,
        storageKeys: storage.keys,
        storageMarkerHits: storage.markerHits.length,
      };
    });

    await scenario("07", "the Color column paints the stored hex, one press sends one PUT, and four readings agree", async () => {
      // The walk returns to the project it created the row on, as the admin: ADM-004p's scenarios ended in a
      // viewer session, and q's edit is a write the viewer cannot make.
      const relogin = await reloginAs(page, origin, "admin");
      const shown = await showFamily(page, FAMILY);
      const opened = await openGlobalWindow(page);
      const before = await windowState(page);
      const row = before.rows.find((entry) => entry.id === CODE_ID);
      assert(row, `the admin's window on ${PROJECT} lost the tenant row: ${JSON.stringify(before.rows.map((entry) => entry.id))}`);
      // What the route holds, read rather than remembered. Scenario 03 sent no colour, so the stored value
      // carries the default the field declares - the value the walk read out of workspace-codes.ts.
      const wireBefore = await codesReader(page, CODES_PATH_A);
      const storedRow = wireBefore.codes.find((entry) => entry.id === CODE_ID);
      assert(storedRow?.codeValues?.[0]?.valueId === VALUE_ID && storedRow?.codeValues?.[0]?.colour === CODE_DEFAULT_COLOUR,
        `the stored value does not answer the default the field declares: ${JSON.stringify(storedRow?.codeValues)}`);
      assert(row.colours[0] === CODE_DEFAULT_COLOUR && row.colourFor[0] === VALUE_ID,
        `the swatch paints ${JSON.stringify(row)} where the wire says ${CODE_DEFAULT_COLOUR} for ${VALUE_ID}`);
      const press = await pressModify(page, CODE_ID);
      const block = await windowState(page);
      assert(block.editBlocks === 1 && block.editTarget === CODE_ID,
        `Modify did not open exactly one block for ${CODE_ID}: ${JSON.stringify({ blocks: block.editBlocks, target: block.editTarget })}`);
      assert(block.identityFields === 0, "the edit block offers a field for an identity column, which the route refuses to change");
      assert(block.editName === CODE_NAME, `the block seeded the name ${JSON.stringify(block.editName)}, not the stored ${JSON.stringify(CODE_NAME)}`);
      assert(block.editGridRows.length === 1 && block.editGridRows[0].valueId === VALUE_ID,
        `the grid is not the one stored value: ${JSON.stringify(block.editGridRows)}`);
      const seeded = block.editGridRows[0];
      assert(seeded.chip === CODE_DEFAULT_COLOUR, `the grid's chip left the stored colour: ${JSON.stringify(seeded)}`);
      // Chrome normalises a colour input's value to lowercase while the chip and the contract keep the
      // uppercase the service writes (normalise_value_colour). The walk says which half is which rather than
      // pretending the two are the same string.
      assert((seeded.colour ?? "").toLowerCase() === CODE_DEFAULT_COLOUR.toLowerCase(),
        `the picker opens on ${JSON.stringify(seeded.colour)} rather than the stored ${CODE_DEFAULT_COLOUR}`);
      assert(seeded.colourDisabled === false, "an admin's colour input opens disabled, so the refusal leg below would prove nothing");
      await page.setInput(`${DIALOG} input[name="editColour__${encodeURIComponent(VALUE_ID)}"]`, PAINT_COLOUR_LOWER);
      const putsBefore = rowEdits.length;
      const readsBefore = requestsTo(CODES_PATH_A, "GET").length;
      const store = await pressAction(page, "update");
      const putsAfter = rowEdits.length;
      if (putsAfter !== putsBefore + 1) await capture(page, "07-store-press-refused-before-the-wire");
      assert(putsAfter === putsBefore + 1,
        `one Store changes press issued ${putsAfter - putsBefore} PUTs; the unit claims exactly one: `
        + `${JSON.stringify({ ...store, onProject: relogin.project, chooserLandedOn: relogin.chooserLandedOn, writes: scenarioWrites("07") })}`);
      const put = rowEdits.at(-1);
      const sent = JSON.parse(put.body || "{}");
      assert(sent.code_id === CODE_ID && sent.name === CODE_NAME && sent.subject_area === "ACTIVITY"
        && sent.scope_kind === SERVER_CONSTANTS.globalScopeKind && sent.scope_key === scope.tenantId,
        `the PUT body does not carry the row's own identity back: ${JSON.stringify(sent).slice(0, 240)}`);
      assert(Array.isArray(sent.values) && sent.values.length === 1 && sent.values[0]?.value_id === VALUE_ID
        && sent.values[0]?.value === VALUE_TEXT && sent.values[0]?.colour === PAINT_COLOUR,
        `the PUT lost or rewrote a value it was not about: ${JSON.stringify(sent.values)}`);
      assert(put.response?.status === 200, `the served PUT answered ${put.response?.status}: ${JSON.stringify(put.response?.json).slice(0, 220)}`);
      assert(put.response?.json?.code?.values?.[0]?.colour === PAINT_COLOUR,
        `the answer did not echo the colour it accepted: ${JSON.stringify(put.response?.json?.code?.values)}`);
      assert(requestsTo(CODES_PATH_A, "GET").length === readsBefore + 1,
        `the accepted PUT was followed by ${requestsTo(CODES_PATH_A, "GET").length - readsBefore} dictionary reads, not the one re-read`);
      const stored = await windowState(page);
      assert(stored.editBlocks === 0, "the edit block stayed open over a write the route accepted");
      assert(stored.notice.includes(CODE_ID), `the window does not report the stored id: ${JSON.stringify(stored.notice.slice(0, 160))}`);
      assert(stored.error === "" && stored.refusal === "" && stored.editRefusal === "",
        `the accepted edit also reported a problem: ${JSON.stringify({ error: stored.error.slice(0, 120), refusal: stored.refusal.slice(0, 120), editRefusal: stored.editRefusal.slice(0, 120) })}`);
      assert(stored.rows.find((entry) => entry.id === CODE_ID)?.colours[0] === PAINT_COLOUR,
        `the re-read paints ${JSON.stringify(stored.rows.find((entry) => entry.id === CODE_ID)?.colours)}`);
      await capture(page, "07-colour-put-accepted-and-read-back");
      // An explicit Reload, so the hex on screen is one the route served after the write rather than the row the
      // client left in place when it closed the block.
      await pressAction(page, "reload");
      const reloaded = await windowState(page);
      assert(reloaded.rows.find((entry) => entry.id === CODE_ID)?.colours[0] === PAINT_COLOUR,
        `the reload paints ${JSON.stringify(reloaded.rows.find((entry) => entry.id === CODE_ID)?.colours)}`);
      assert(reloaded.editBlocks === 0 && reloaded.error === "", "the reload reopened the edit block or kept a refusal up");
      // The tenant half, which is the sentence D-731 booked and D-742 extends: a colour written through one
      // project is the same tenant fact another project reads, with nothing written from there.
      await closeGlobalWindow(page);
      const editsBeforeOther = rowEdits.length;
      await openProject(page, OTHER);
      await showFamily(page, FAMILY);
      await openGlobalWindow(page);
      const other = await windowState(page);
      const otherRow = other.rows.find((entry) => entry.id === CODE_ID);
      assert(otherRow?.colours[0] === PAINT_COLOUR,
        `${OTHER} reads the colour ${JSON.stringify(otherRow?.colours)} after ${PROJECT} painted it`);
      const wireOther = await codesReader(page, CODES_PATH_B);
      assert(wireOther.codes.find((entry) => entry.id === CODE_ID)?.codeValues?.[0]?.colour === PAINT_COLOUR,
        `${OTHER}'s wire read disagrees with its own swatch: ${JSON.stringify(wireOther.codes.find((entry) => entry.id === CODE_ID)?.codeValues)}`);
      assert(rowEdits.length === editsBeforeOther, `reading the colour from ${OTHER} wrote to it`);
      await capture(page, "07b-painted-colour-from-the-other-project");
      // The window this scenario opened on the other project closes here. Handing an open modal to the next
      // scenario is what made 08's rail press look like a covered control: the dialog was the cover.
      await closeGlobalWindow(page);
      return {
        familyOnAdminSession: shown,
        sessionProject: relogin.project,
        chooserLandedOn: relogin.chooserLandedOn,
        hadToReopen: relogin.hadToReopen,
        pressesToOpen: opened.attempts,
        modifyPress: press.point,
        seededFromRead: seeded,
        defaultColour: CODE_DEFAULT_COLOUR,
        painted: PAINT_COLOUR,
        puts: putsAfter - putsBefore,
        sentBody: { code_id: sent.code_id, name: sent.name, scope_kind: sent.scope_kind, scope_key: sent.scope_key, values: sent.values },
        answeredStatus: put.response?.status,
        answeredColour: put.response?.json?.code?.values?.[0]?.colour ?? null,
        reloadedColour: reloaded.rows.find((entry) => entry.id === CODE_ID)?.colours?.[0] ?? null,
        otherProjectColour: otherRow?.colours?.[0] ?? null,
        otherProjectWire: wireOther.codes.find((entry) => entry.id === CODE_ID)?.codeValues?.[0] ?? null,
        writesFromOther: 0,
      };
    });

    await scenario("08", "the name is editable and the identity is not: the window renames, a moving PUT is refused 409", async () => {
      // Back to the project the row was written from, so the client's own PUT lands on the path this walk names.
      await openProject(page, PROJECT);
      await showFamily(page, FAMILY);
      await openGlobalWindow(page);
      const before = await windowState(page);
      const row = before.rows.find((entry) => entry.id === CODE_ID);
      assert(row?.colours[0] === PAINT_COLOUR,
        `the colour 07 painted is not on the row 08 starts from: ${JSON.stringify(row?.colours)}`);
      const press = await pressModify(page, CODE_ID);
      const block = await windowState(page);
      assert(block.identityFields === 0, "an identity field appeared in the edit block between scenarios");
      assert(block.editName === CODE_NAME, `the block seeded ${JSON.stringify(block.editName)} after the reload`);
      await typeInto(page, "editName", EDITED_NAME);
      const putsBefore = rowEdits.length;
      const rename = await pressAction(page, "update");
      if (rowEdits.length !== putsBefore + 1) await capture(page, "08-rename-press-refused-before-the-wire");
      assert(rowEdits.length === putsBefore + 1,
        `one rename press issued ${rowEdits.length - putsBefore} PUTs, not the one the window owes: `
        + JSON.stringify({ ...rename, writes: scenarioWrites("08") }));
      const put = rowEdits.at(-1);
      const sent = JSON.parse(put.body || "{}");
      assert(put.response?.status === 200, `the rename answered ${put.response?.status}: ${JSON.stringify(put.response?.json).slice(0, 220)}`);
      assert(sent.name === EDITED_NAME && sent.code_id === CODE_ID && sent.subject_area === "ACTIVITY"
        && sent.scope_kind === SERVER_CONSTANTS.globalScopeKind && sent.scope_key === scope.tenantId,
        `the rename PUT is not the stored row with one column changed: ${JSON.stringify(sent).slice(0, 240)}`);
      assert(sent.values?.[0]?.colour === PAINT_COLOUR,
        `the rename dropped the colour 07 stored: ${JSON.stringify(sent.values)}`);
      const renamed = await windowState(page);
      assert(renamed.editBlocks === 0 && renamed.notice.includes(CODE_ID),
        `the window did not close the block over an accepted rename: ${JSON.stringify({ blocks: renamed.editBlocks, notice: renamed.notice.slice(0, 160) })}`);
      assert(renamed.rows.find((entry) => entry.id === CODE_ID)?.cells.join(" |").includes(EDITED_NAME),
        `the read-back does not list the new name: ${JSON.stringify(renamed.rows.find((entry) => entry.id === CODE_ID)?.cells)}`);
      // The row the window cannot draw: the same code id, the same tenant scope, a different subject area. The
      // edit block offers no field for it (identityFields above), so this PUT is the walk's own, and the answer
      // it earns is the reason the field does not exist.
      const probe = await inPageRequest(page, "PUT", ROW_PATH_A, {
        code_id: CODE_ID,
        name: EDITED_NAME,
        subject_area: "RSRC",
        scope_kind: SERVER_CONSTANTS.globalScopeKind,
        scope_key: scope.tenantId,
        values: [{ value_id: VALUE_ID, value: VALUE_TEXT, description: null, colour: PAINT_COLOUR }],
      });
      assert(probe.status === 409, `an edit that moves the row answered ${probe.status}, not the 409 the repository raises: ${JSON.stringify(probe).slice(0, 220)}`);
      assert(probe.code === "IMMUTABLE_CODE_IDENTITY",
        `the refusal is not the named identity rule: ${JSON.stringify(probe.json).slice(0, 220)}`);
      const after = await windowState(page);
      await pressAction(page, "reload");
      const reloaded = await windowState(page);
      const stillRow = reloaded.rows.find((entry) => entry.id === CODE_ID);
      assert(reloaded.editBlocks === 0 && reloaded.error === "",
        `the refused probe left a block open or a sentence up: ${JSON.stringify({ blocks: reloaded.editBlocks, error: reloaded.error.slice(0, 160) })}`);
      assert(stillRow && stillRow.cells.join(" |").includes(EDITED_NAME) && stillRow.colours[0] === PAINT_COLOUR,
        `the refused probe changed the row after all: ${JSON.stringify(stillRow?.cells)} ${JSON.stringify(stillRow?.colours)}`);
      assert(!reloaded.rows.some((entry) => entry.cells.join(" |").includes("RSRC")),
        "a refused identity move left the row listing the area it was refused");
      const wire = await codesReader(page, CODES_PATH_A);
      const stored = wire.codes.find((entry) => entry.id === CODE_ID);
      assert(stored?.area === "ACTIVITY" && stored?.name === EDITED_NAME && stored?.codeValues?.[0]?.colour === PAINT_COLOUR,
        `the wire disagrees with the window about what survived: ${JSON.stringify({ area: stored?.area, name: stored?.name, values: stored?.codeValues })}`);
      assert(rowEdits.filter((entry) => entry.scenario === "08" && entry.response?.status === 200).length === 1,
        `scenario 08 issued ${rowEdits.filter((entry) => entry.scenario === "08").length} row PUTs; one accepted, one refused is the claim`);
      await capture(page, "08-renamed-and-identity-refused");
      return {
        modifyPress: press.point,
        sentBody: { name: sent.name, subject_area: sent.subject_area, scope_key: sent.scope_key },
        renameStatus: put.response?.status,
        identityProbe: { status: probe.status, code: probe.code, messageKey: probe.json?.message_key ?? null },
        rowAfterReload: stillRow?.cells ?? null,
        colourAfterProbe: stillRow?.colours?.[0] ?? null,
        wireRow: { id: stored?.id, name: stored?.name, area: stored?.area, values: stored?.codeValues },
        stateCarriedByWindow: after.rows.length,
      };
    });

    await scenario("09", "a viewer's edit is refused where it can be predicted, and the served refusal is what disables the colour column", async () => {
      const relogin = await reloginAs(page, origin, "viewer");
      await showFamily(page, FAMILY);
      await openGlobalWindow(page);
      const before = await windowState(page);
      const row = before.rows.find((entry) => entry.id === CODE_ID);
      assert(row?.colours[0] === PAINT_COLOUR && row?.modifyFor === CODE_ID,
        `the viewer's read does not carry what the admin wrote: ${JSON.stringify(row)}`);
      // Help states the disabled column as a fact about the dialog; nothing served answers "what may this
      // session do", so the window learns it by being refused. Asserting the remembered answer here would
      // prove the walk once and nothing after a gate change - so the leg asserts the client's *rule*
      // (main.ts: editBlocked = code === "PRIVILEGE_DENIED") and lets the served code decide the branch.
      const press = await pressModify(page, CODE_ID);
      const open = await windowState(page);
      assert(open.editBlocks === 1, `a viewer cannot open the edit block: ${JSON.stringify({ blocks: open.editBlocks, error: open.error.slice(0, 160) })}`);
      assert(open.editGridRows.every((entry) => entry.colourDisabled === false),
        `the colour inputs were disabled before any refusal: ${JSON.stringify(open.editGridRows)}`);
      // First the refusals the client owes without a wire call, so the disable below cannot be blamed for a
      // field the walk never got to submit. A half-filled Add row, then a value id the row already holds.
      await typeInto(page, "newValue", "Adm004qHalfRow");
      const putsBeforeLocal = rowEdits.length;
      await pressAction(page, "update");
      const halfRow = await windowState(page);
      assert(rowEdits.length === putsBeforeLocal, "a half-filled Add row reached the wire; the client is supposed to refuse it first");
      assert(halfRow.editRefusal === mappedDictionaryError("FIELD_REQUIRED"),
        `the half-row refusal is not the module's FIELD_REQUIRED sentence: ${JSON.stringify(halfRow.editRefusal.slice(0, 160))}`);
      assert(halfRow.addRow[1] === "Adm004qHalfRow",
        `the refused Add row did not keep what was typed: ${JSON.stringify(halfRow.addRow)}`);
      await typeInto(page, "newValueId", VALUE_ID);
      await pressAction(page, "update");
      const duplicate = await windowState(page);
      assert(rowEdits.length === putsBeforeLocal, "a duplicate value id reached the wire; the client is supposed to refuse it first");
      assert(duplicate.editRefusal === mappedDictionaryError("DUPLICATE_CODE_VALUE"),
        `the duplicate refusal is not the module's sentence: ${JSON.stringify(duplicate.editRefusal.slice(0, 160))}`);
      assert(duplicate.addRow[0] === VALUE_ID && duplicate.addRow[1] === "Adm004qHalfRow",
        `the second refusal dropped the draft the first one kept: ${JSON.stringify(duplicate.addRow)}`);
      // Now the write the route has to answer. Clear the Add row first so the PUT carries only the stored row.
      await typeInto(page, "newValueId", "");
      await typeInto(page, "newValue", "");
      await page.setInput(`${DIALOG} input[name="editColour__${encodeURIComponent(VALUE_ID)}"]`, "#00ff00");
      const putsBefore = rowEdits.length;
      const viewerPress = await pressAction(page, "update");
      if (rowEdits.length !== putsBefore + 1) await capture(page, "09-viewer-press-refused-before-the-wire");
      assert(rowEdits.length === putsBefore + 1,
        "the viewer's Store changes press issued " + (rowEdits.length - putsBefore)
        + " PUTs, not the one the window owes: " + JSON.stringify({ ...viewerPress, writes: scenarioWrites("09") }));
      const put = rowEdits.at(-1);
      const answer = put.response ?? null;
      assert(answer?.status === 403, `the served answer was ${answer?.status}, not 403: ${JSON.stringify(answer).slice(0, 220)}`);
      const servedCode = String(answer.json?.code ?? "");
      assert(/AUTHORIZATION|PRIVILEGE/.test(servedCode),
        `the edit refusal does not name an authorization code: ${JSON.stringify(answer.json).slice(0, 220)}`);
      report.viewerEditRefusal = {
        status: answer.status,
        code: servedCode,
        messageKey: answer.json?.message_key ?? null,
        privilege: answer.json?.details?.privilege ?? null,
        helpPage: answer.json?.details?.help_page ?? null,
      };
      const after = await windowState(page);
      assert(after.error === mappedDictionaryError(servedCode),
        `the window's ${servedCode} sentence is not the module's: ${JSON.stringify({ rendered: after.error.slice(0, 160), expected: mappedDictionaryError(servedCode).slice(0, 160) })}`);
      // The rule, stated as a rule: the column goes dark on the privilege refusal and stays lit on any other.
      const colourDisabledForViewer = after.editGridRows.every((entry) => entry.colourDisabled === true);
      assert(colourDisabledForViewer === (servedCode === "PRIVILEGE_DENIED"),
        `the client's disable rule no longer matches the refusal it got: ${JSON.stringify({ code: servedCode, colourInputsDisabled: colourDisabledForViewer, rows: after.editGridRows })}`);
      if (servedCode === "PRIVILEGE_DENIED") {
        assert(after.editGridRows.every((entry) => entry.colourDisabled === true) && after.addRowDisabled === true,
          `the privilege refusal did not disable the column: ${JSON.stringify(after.editGridRows)}`);
        assert(after.colourNote.includes("G57530-01 p. 63"),
          `the blocked note no longer cites the privilege matrix page: ${JSON.stringify(after.colourNote.slice(0, 200))}`);
      } else {
        assert(after.editGridRows.every((entry) => entry.colourDisabled === false),
          `a non-privilege refusal disabled the column, which the shipped rule says it must not: ${JSON.stringify(after.editGridRows)}`);
        assert(!after.colourNote.includes("G57530-01 p. 63"), "the blocked note painted without a privilege refusal");
      }
      assert(after.editBlocks === 1, "a refused edit closed the block, which would throw away what the operator typed");
      // And the read-back that settles it: 07's colour and 08's name are the row the viewer was refused to change.
      await pressAction(page, "reload");
      const reloaded = await windowState(page);
      const survivor = reloaded.rows.find((entry) => entry.id === CODE_ID);
      assert(reloaded.editBlocks === 0 && reloaded.error === "",
        `the reload kept the refused block or the refusal sentence up: ${JSON.stringify({ blocks: reloaded.editBlocks, error: reloaded.error.slice(0, 160) })}`);
      assert(survivor?.cells.join(" |").includes(EDITED_NAME) && survivor?.colours[0] === PAINT_COLOUR,
        `the refused edit changed the row after all: ${JSON.stringify(survivor?.cells)} ${JSON.stringify(survivor?.colours)}`);
      const wire = await codesReader(page, CODES_PATH_A);
      const stored = wire.codes.find((entry) => entry.id === CODE_ID);
      assert(stored?.name === EDITED_NAME && stored?.codeValues?.[0]?.colour === PAINT_COLOUR,
        `the wire shows a colour or name the refused viewer write wrote: ${JSON.stringify({ name: stored?.name, values: stored?.codeValues })}`);
      const storage = await storageScan(page);
      assert(storage.markerHits.length === 0,
        `the viewer's session cached the edit markers: ${JSON.stringify(storage.markerHits.map((entry) => `${entry.kind}/${entry.key}`))}`);
      await closeGlobalWindow(page);
      return {
        relogin,
        modifyPress: press.point,
        localRefusals: [
          { step: "half-filled Add row", put: 0, sentence: halfRow.editRefusal.slice(0, 120), typedRowKept: halfRow.addRow[1] },
          { step: "duplicate value id", put: 0, sentence: duplicate.editRefusal.slice(0, 120), draftKept: duplicate.addRow },
        ],
        servedStatus: answer.status,
        servedCode,
        colourColumnDisabled: after.editGridRows.map((entry) => entry.colourDisabled),
        addRowDisabled: after.addRowDisabled,
        blockedNoteNamesMatrix: after.colourNote.includes("G57530-01 p. 63"),
        rowsAfterRefusal: after.rows.map((entry) => `${entry.id}=${entry.colours.join(",")}`),
        rowsReloaded: reloaded.rows.map((entry) => `${entry.id}=${entry.colours.join(",")}`),
        wireRowAfterRefusal: { name: stored?.name, values: stored?.codeValues },
        storageMarkerHits: storage.markerHits.length,
      };
    });

    // Nothing this walk does is allowed to write outside four places: the two dictionary collections it creates
    // on, the one row it edits, the row path it probes for a missing verb, and the project open/close the
    // preview needs to change pages.
    assert(otherWrites.length === 0,
      `writes this walk cannot name: ${JSON.stringify(otherWrites.map((entry) => `${entry.method} ${pathOf(entry)} @${entry.scenario}`))}`);
    assert(sessionWrites.every((entry) => SESSION_WRITE.test(pathOf(entry))),
      `unexpected session writes: ${JSON.stringify(sessionWrites.map((entry) => pathOf(entry)))}`);
    assert(authRequests.every((entry) => /\/preview\/(login|logout)$/.test(pathOf(entry))),
      `auth bucket drifted: ${JSON.stringify(authRequests.map((entry) => pathOf(entry)))}`);
    // The blast radius: the walk's own identifiers leave the dictionary routes and go nowhere else.
    const needles = [CODE_ID, PLANT_ID, REFUSED_ID, CODE_NAME, VALUE_TEXT, EDITED_NAME, PAINT_COLOUR];
    const strays = [];
    for (const entry of apiRequests) {
      if (DICTIONARY_PATHS.includes(pathOf(entry))) continue;
      const haystack = `${entry.url}\n${entry.body ?? ""}`;
      for (const needle of needles) if (haystack.includes(needle)) strays.push(`${entry.method} ${pathOf(entry)} carries ${needle}`);
    }
    assert(strays.length === 0, `the walk's markers reached another route: ${JSON.stringify(strays)}`);
    const stringExceptions = exceptions.map((entry) => entry.text ?? String(entry));
    assert(stringExceptions.length === 0, `page exceptions: ${JSON.stringify(stringExceptions).slice(0, 400)}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors).slice(0, 400)}`);
    assert(report.derived.sentinel === SERVER_CONSTANTS.sentinel, "the artifact stopped carrying the sentinel it measured against");
    // q's own write census, in the same spirit as the POST count scenario 06 signs for: the walk PUTs the row
    // path four times (admin colour, admin rename, the refused identity probe, the refused viewer edit), two
    // of which the route accepted, one it refused 409 and one 403 - and every one of them is a leg that
    // asserts its own answer, so a fifth PUT is an unaccounted write rather than a passing count.
    const editCensus = {
      total: rowEdits.length,
      byScenario: SCENARIO_IDS.map((id) => `${id}:${rowEdits.filter((entry) => entry.scenario === id).length}`).join(","),
      accepted: rowEdits.filter((entry) => entry.response?.status === 200).length,
      conflict: rowEdits.filter((entry) => entry.response?.status === 409).length,
      denied: rowEdits.filter((entry) => entry.response?.status === 403).length,
      unresponded: rowEdits.filter((entry) => !entry.response).length,
      onOtherProject: rowEdits.filter((entry) => pathOf(entry) === ROW_PATH_B).length,
    };
    assert(editCensus.total === 4 && editCensus.accepted === 2 && editCensus.conflict === 1
      && editCensus.denied === 1 && editCensus.unresponded === 0 && editCensus.onOtherProject === 0,
      `the row edits are not the four this walk can name: ${JSON.stringify(editCensus)}`);
    assert(rowEdits.every((entry) => ["07", "08", "09"].includes(entry.scenario)),
      `a row edit came from a scenario that does not edit rows: ${JSON.stringify(rowEdits.map((entry) => entry.scenario))}`);
    await capture(page, "09b-final-workspace-state");

    report.scope = scope;
    report.codesWrites = codesPosts();
    report.verbProbes = verbProbes.map((entry) => ({
      method: entry.method, path: pathOf(entry), scenario: entry.scenario,
      status: entry.response?.status ?? null, code: entry.response?.json?.code ?? null,
    }));
    report.rowEdits = rowEditRecords();
    report.editCensus = editCensus;
    report.responseCount = responses.length;
    report.unaccountedWrites = otherWrites.length;
    report.strayMarkerRequests = strays.length;
  } catch (error) {
    threw = error;
  } finally {
    // Release before the write, the way CB-58 pins it: a preview stopped after the artifact is serialised can
    // keep the runner's port while the stamp certifies only the survivors.
    let releaseFailure = null;
    try {
      if (chrome?.stop) await chrome.stop();
      if (witness?.stop) await witness.stop();
    } catch (error) {
      releaseFailure = error;
    }
    if (report) {
      // A leg that threw never records itself, and stampWitnessReport would certify the surviving legs as
      // passed. The CI verdict step reads that as GREEN, so an aborted run is recorded as its missing legs
      // failing instead - the contract is nine named scenarios, six that ADM-004p booked and three that
      // ADM-004q added, spelled with the two statuses the register sync accepts
      // (scenario-register-row-sync.mjs:580) so even a red artifact stays readable by it.
      for (const id of SCENARIO_IDS) {
        if (scenarios.some((entry) => entry.id === id)) continue;
        scenarios.push({
          id,
          name: `${id} did not complete`,
          at: new Date().toISOString(),
          status: "fail",
          reason: String(threw?.message ?? threw ?? "the run stopped before this scenario").slice(0, 300),
        });
      }
      if (threw) log(`first failure: ${String(threw?.stack ?? threw).slice(0, 1500)}`);
      // Every 4xx this walk wants is a refusal it asserted: the two verbs with no route (scenario 05), the
      // viewer's create (scenario 06), the identity move (08) and the viewer's edit (09). ADM-004p booked a
      // third 404 here for PUT; q put a handler behind that verb, so claiming it would be claiming a refusal
      // the tree no longer serves. Anything unexplained stays unattributed and reddens the attribution.
      const claims = [
        {
          scenario: "05",
          reason: "PATCH on the catalogue row path has no route (404 ROUTE_NOT_FOUND), which is why parity rows 134-135 stay GAP",
          urlPath: ROW_PATH_B,
          status: 404,
          count: 1,
        },
        {
          scenario: "05",
          reason: "DELETE on the catalogue row path has no route (404 ROUTE_NOT_FOUND), which is why parity rows 134-135 stay GAP",
          urlPath: ROW_PATH_B,
          status: 404,
          count: 1,
        },
        {
          scenario: "08",
          reason: "a PUT that moves the stored row to another subject area is refused 409 IMMUTABLE_CODE_IDENTITY, which is why the edit block draws no field for it",
          urlPath: ROW_PATH_A,
          status: 409,
          count: 1,
        },
        {
          scenario: "09",
          reason: report.viewerEditRefusal
            ? `the viewer persona's tenant-wide edit is refused by the served gate as ${report.viewerEditRefusal.code}${report.viewerEditRefusal.privilege ? ` (box ${report.viewerEditRefusal.privilege})` : ""}, which is what disabled the colour column`
            : "the viewer persona's tenant-wide edit is refused by the served gate on the row path",
          urlPath: ROW_PATH_A,
          status: 403,
          count: 1,
        },
        {
          scenario: "06",
          reason: report.viewerRefusal
            ? `the viewer persona's tenant-wide create is refused by the served gate as ${report.viewerRefusal.code}${report.viewerRefusal.privilege ? ` (box ${report.viewerRefusal.privilege})` : ""}, which is what the window rendered`
            : "the viewer persona's tenant-wide create is refused by the served gate (privilege_gates.py:807-816)",
          urlPath: CODES_PATH_A,
          status: 403,
          count: 1,
        },
      ];
      const attribution = attributeWitnessNoise(report, "apiFailures", claims);
      report.noiseAttribution = attribution;
      // An unexplained refusal, or a refusal this walk asserted that never arrived, is a failed leg - but it is
      // recorded as one instead of thrown here. witness-boot.mjs:65-69 says the report must be stamped on every
      // exit path, green or not, and asserting inside this finally block deleted witness.json along with the
      // screenshots and the first-failure line: run 51876096951 died that way, and the only surviving evidence
      // was the Actions log. The run still exits 1, because `threw` is set and the check after the block says so.
      if (attribution.unclaimed || attribution.unusedClaims) {
        const consumed = new Set((report.claimedApiFailures ?? []).map((entry) => entry?.claimedBy));
        for (const claim of claims) {
          if (consumed.has(claim.reason)) continue;
          const leg = scenarios.find((entry) => entry.id === claim.scenario);
          if (leg && leg.status === "pass") {
            leg.status = "fail";
            leg.reason = `the refusal this leg asserted never arrived: ${claim.reason}`;
          }
        }
        for (const entry of report.unclaimedApiFailures ?? []) {
          const leg = scenarios.find((item) => item.id === entry?.scenario);
          if (leg && leg.status === "pass") {
            leg.status = "fail";
            leg.reason = `noise the walk cannot account for: ${JSON.stringify(entry).slice(0, 240)}`;
          }
        }
        threw = threw ?? new Error(`noise the walk cannot account for: ${JSON.stringify(attribution)}`);
      }
      report.scenarios = scenarios;
      report.screenshots = screenshots;
      report.exceptions = exceptions;
      report.consoleErrors = consoleErrors;
      report.sessionWrites = sessionWrites.map((entry) => pathOf(entry));
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
      log(`noise: ${JSON.stringify(attribution)}`);
      log(`/api/ requests: ${apiRequests.length}, writes: ${apiRequests.filter((e) => ["POST", "PUT", "PATCH", "DELETE"].includes(e.method)).length}, bodies read: ${responses.length}`);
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
