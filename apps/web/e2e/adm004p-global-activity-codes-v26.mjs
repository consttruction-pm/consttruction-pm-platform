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
 *   register rows 127-135 are written against; this deployment stores a code as id, name, subject area,
 *   scope and values and refuses to change or remove a stored row, so three of those rows can move and six
 *   cannot, and this walk is what shows the difference rather than asserts it.
 *   G57530-01 p. 63 and G57535-02 p. 483 are the privilege matrix pages carrying Add / Edit / Delete Global
 *   Activity Codes; only "sp-project-manager" is seeded with the edit box (security_profiles.py:325), and
 *   add implies edit and edit implies delete in the catalogue itself (security_privileges.py:247-267).
 *
 * What the unit changed, and which layer each claim belongs to:
 *   src/construction_pm/http/project_lifecycle_routes.py:11079-11090 - a body that says GLOBAL is now filed
 *   at `global_catalogue_scope(context.tenant_id)` instead of the opened project's scope; the sentinel is
 *   `GLOBAL_CATALOGUE_PROJECT_ID` at src/construction_pm/p6_code_repository.py:23-24 and the merged read is
 *   `P6CodeAPI.definitions`. src/construction_pm/privilege_gates.py:807-816, :878 divert a Global write to
 *   the Chapter 8 box. Client side: apps/web/src/workspace-code-dictionary.ts owns the three windows' words,
 *   scope filter and validator; workspace-dialogs.ts:3411 paints the window; main.ts:5489-5556 sends the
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
 * and then asks the served route itself: PUT, PATCH and DELETE on the row path answer 404 ROUTE_NOT_FOUND.
 * That is why rows 130-135 (Assign color, Edit codes, Edit values, Edit color, Delete codes, Delete values)
 * stay GAP after this unit, and why rows 127-129 move to PARTIAL and no further: the create is witnessed,
 * the colour column is not a contract.
 *
 * Six scenarios, all of them required:
 *   01 the Dictionaries rail section is off a first-run rail, the product's own Customize brings it back,
 *      and dict.global-codes opens a window that says what it stores and where.
 *   02 the empty state is a scope filter over rows that exist: one project-scope activity code is planted on
 *      the same route, and the window still lists nothing while the wire lists that row.
 *   03 Add issues exactly one POST, whose body names the tenant and whose response names the catalogue's
 *      sentinel project and revision 0; the row appears only after the re-read returns it.
 *   04 the tenant claim: the same row is listed by the same window on preview-nse-02, with no write of any
 *      kind sent from that project, and the row's own scope still names the sentinel, not either project.
 *   05 the five Help controls this contract cannot store are absent, a planted mutant proves the census can
 *      see one, and PUT/PATCH/DELETE on the row path are refused by the route, not by the client.
 *   06 a viewer session presses the same Add: the served gate refuses, the window renders the served code in
 *      the operator's own language instead of a fake success, and a reload proves nothing was stored.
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
 * p6_code_repository.py:23-25 is the only place these three values are allowed to be spelled: the comment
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

const FAMILY = "dictionaries";
const COMMAND = "dict.global-codes";
const NAME = "global-codes";
const DIALOG = 'dialog[data-desktop-dialog="global-codes"]';
const CODES_PATH_A = `/api/projects/${PROJECT}/p6/codes`;
const CODES_PATH_B = `/api/projects/${OTHER}/p6/codes`;
const ROW_PATH_B = `${CODES_PATH_B}/${CODE_ID}`;
const DICTIONARY_PATHS = [CODES_PATH_A, CODES_PATH_B, ROW_PATH_B];
const SESSION_WRITE = /\/api\/projects\/[^/]+\/(open|close)$/;
const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06"];

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiRequests = [];
const responses = [];
const codesWrites = [];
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
      // The walk's own mutant, so an absence census that cannot see a planted control is worthless.
      mutantCount: dialog.querySelectorAll("[data-adm004p-mutant]").length,
    };
  })()`);
}

/**
 * The sentence the shipped module paints for one served dictionary code.
 *
 * Read out of workspace-code-dictionary.ts, not retyped: CODE_DICTIONARY_ERROR_CODES maps a code to
 * `[english, persian]` (:337 onward) and describeCodeDictionaryError falls back to a sentence that does name the
 * raw code (:420-425). Scenario 06 needs the distinction because the mapped sentences for AUTHORIZATION_DENIED
 * (:397) and PRIVILEGE_DENIED (:404) contain no code at all - demanding the code there would assert prose this
 * unit does not own, and would fail on a product that is behaving exactly as shipped.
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
      })) : null,
    };
  })()`, { awaitPromise: true });
}

/**
 * The walk's own write instrument: the same route, the same session, the same headers the client sends.
 *
 * Two legs need a request the window cannot make - a project-scope control row in 02, and the three verbs
 * that have no route in 05 - and both have to be honest about who sent them. The CSRF token is read from the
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
  const needles = [CODE_ID, PLANT_ID, REFUSED_ID, CODE_NAME, VALUE_TEXT];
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
  if (before) return { family: familyId, alreadyOnRail: true, ticked: false, menu: null };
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
  await page.realClick(button);
  // Scoped to the menu element the press is meant to open (it is appended to document.body,
  // workspace-toolbar-view.ts:563-572), so a leftover node from an earlier leg cannot satisfy the wait.
  await page.waitFor(`Boolean(document.querySelector('.cp-tool-menu [data-tool-menu-action="open-customize"]'))`, "rail customization menu", 6000);
  await page.evaluate(`(() => { const b = document.querySelector('[data-tool-menu-action="open-customize"]'); b?.scrollIntoView({ block: "center" }); return true; })()`);
  await page.realClick('[data-tool-menu-action="open-customize"]');
  await page.waitForSelector("dialog[data-tool-customize-dialog]", "Customize dialog", 8000);
  const row = `[data-tool-customize-family="${familyId}"] .cp-tool-customize-check`;
  await page.evaluate(`(() => { document.querySelector(${JSON.stringify(`[data-tool-customize-family="${familyId}"]`)})?.scrollIntoView({ block: "center" }); return true; })()`);
  const checked = await page.evaluate(`document.querySelector(${JSON.stringify(row)})?.getAttribute("aria-checked") ?? null`);
  assert(checked === "false", `${familyId} is not listed unchecked in Customize Toolbars: ${checked}`);
  await page.realClick(row);
  await page.waitFor(`Boolean(document.querySelector('[data-tool-family="${familyId}"]'))`, `${familyId} toolbar back on the rail`, 8000);
  await page.evaluate(`(() => { document.querySelector("dialog[data-tool-customize-dialog] [data-tool-customize-close]")?.click(); return true; })()`);
  await sleep(400);
  return { family: familyId, alreadyOnRail: false, ticked: true, menu };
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
  const point = await page.evaluate(`(() => {
    const b = document.querySelector(${JSON.stringify(selector)});
    if (!b) return null;
    const r = b.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return {
      ownsPoint: hit === b || b.contains(hit),
      disabled: b.disabled === true,
      rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
    };
  })()`);
  assert(point, `the window has no ${action} control`);
  assert(!point.disabled, `the ${action} control is disabled at press time (the window is still busy): ${JSON.stringify(point)}`);
  assert(point.ownsPoint, `the ${action} control does not own its press point: ${JSON.stringify(point)}`);
  await page.realClick(selector);
  await page.waitFor(`(() => {
    const d = document.querySelector(${JSON.stringify(DIALOG)});
    if (!d) return false;
    if (d.querySelector("[data-code-dictionary-busy]")) return false;
    if (${JSON.stringify(action)} === "reload") return true;
    return Boolean(d.querySelector("[data-code-dictionary-notice],[data-code-dictionary-refusal],[data-code-dictionary-error]"));
  })()`, `${NAME} window answered the ${action} press`, 30000);
  await settleResponses();
  return { selector, point };
}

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
  return { chooser };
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
      row: "parity register rows 127-135 - the nine Global Activity Code procedures of Help v26 ch. 3 (printed pp. 145-148) that had a wire contract and a client window but no served-browser witness: three become PARTIAL because the create is now witnessed end to end, six stay GAP because this deployment has no colour contract and no edit or delete verb at all",
      clauses: [
        "the Dictionaries section is off a first-run rail, the product's own Customize brings it back, and dict.global-codes opens a window that names its caption, its tenant-wide store and the controls it does not draw",
        "the window's empty state is a scope filter over rows that exist: a project-scope activity code planted on the same route is listed by the wire and not by the window",
        "Add issues exactly one POST whose body carries the tenant key and GLOBAL, and whose answer names the catalogue's sentinel project at the catalogue's fixed revision",
        "the same window on the tenant's other preview project lists that row with no write sent from there, and the row's own scope still names neither project",
        "Colour, Max Length, Scope/EPS, Shift Up/Down and Delete are absent from the served window - a planted set of the same five is counted by the same census - and PUT, PATCH and DELETE on the row path are refused by the route with 404 ROUTE_NOT_FOUND",
        "a viewer session pressing the same Add is refused by the served gate, the window renders the served code instead of a success notice, and a reload proves the refused row was never stored",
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
        rowProbe: ROW_PATH_B,
      },
      markers: { codeId: CODE_ID, codeName: CODE_NAME, valueId: VALUE_ID, valueText: VALUE_TEXT, plantId: PLANT_ID, refusedId: REFUSED_ID },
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
        && state.limits.includes("Shift Up/Down") && state.limits.includes("Delete"),
        `the limits sentence stops naming Help's controls: ${JSON.stringify(state.limits.slice(0, 200))}`);
      assert(state.limits.includes("stay open rows"),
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

    await scenario("05", "Help's five absent controls, a planted set the census can see, and three verbs with no route", async () => {
      const clean = await windowState(page);
      const absent = {
        colourControls: clean.colourControls,
        maxLengthControls: clean.maxLengthControls,
        editControls: clean.editControls,
        deleteControls: clean.deleteControls,
        shiftControls: clean.shiftControls,
        scopePicker: clean.scopePicker,
        epsOptions: clean.epsOptions,
        colorInputs: clean.colorInputs,
      };
      assert(Object.values(absent).every((count) => count === 0),
        `the window draws a control this contract cannot store: ${JSON.stringify(absent)}`);
      assert(clean.mutantCount === 0, "a planted mutant from an earlier leg is still in the served window");
      // The same instrument, aimed at a control the product does not ship. Without this half the census above
      // is a probe that cannot see anything, and an absence claim from it is worth nothing.
      const planted = await plantMutantControls(page);
      assert(planted.planted && planted.nodes === 5, `the mutant did not plant five controls: ${JSON.stringify(planted)}`);
      const sighted = await windowState(page);
      assert(sighted.colourControls >= 1 && sighted.maxLengthControls >= 1 && sighted.deleteControls >= 1
        && sighted.shiftControls >= 1 && sighted.scopePicker >= 1 && sighted.colorInputs === 1
        && sighted.epsOptions === 1 && sighted.mutantCount === 5,
        `the census cannot see a planted control set: ${JSON.stringify({
          colourControls: sighted.colourControls, maxLengthControls: sighted.maxLengthControls,
          deleteControls: sighted.deleteControls, shiftControls: sighted.shiftControls,
          scopePicker: sighted.scopePicker, colorInputs: sighted.colorInputs,
          epsOptions: sighted.epsOptions, mutantCount: sighted.mutantCount,
        })}`);
      const removed = await removeMutantControls(page);
      assert(removed === 0, `the mutant survived its own removal: ${removed}`);
      const after = await windowState(page);
      assert(after.mutantCount === 0 && after.deleteControls === 0,
        `the window still carries the planted controls: ${JSON.stringify({ mutant: after.mutantCount, delete: after.deleteControls })}`);
      // The verbs Help's procedures use, asked of the route directly. Three refusals, claimed at the end.
      const verbs = [];
      for (const method of ["PUT", "PATCH", "DELETE"]) {
        const answer = await inPageRequest(page, method, ROW_PATH_B, { name: "Adm004p Verb Probe" });
        verbs.push({ method, status: answer.status, code: answer.code });
        assert(answer.status === 404, `the served route answered ${method} on the row path with ${answer.status}: ${JSON.stringify(answer).slice(0, 200)}`);
        assert(answer.code === "ROUTE_NOT_FOUND",
          `${method} ${ROW_PATH_B} answered ${JSON.stringify(answer.code)}; rows 130-135 stay GAP only while no route exists`);
      }
      assert(verbProbes.length === 3, `the walk counts ${verbProbes.length} row-verb probes, not three`);
      assert(verbProbes.every((entry) => entry.scenario === "05"), "a row-verb probe was issued outside this scenario");
      const stillThere = await windowState(page);
      assert(stillThere.rows.some((entry) => entry.id === CODE_ID),
        "the DELETE probe removed the row: the catalogue is not read-only after all");
      await capture(page, "05-absent-controls-and-three-404-verbs");
      return {
        absentControls: absent,
        mutant: { ...planted, counted: { colourControls: sighted.colourControls, deleteControls: sighted.deleteControls, shiftControls: sighted.shiftControls, maxLengthControls: sighted.maxLengthControls, scopePicker: sighted.scopePicker, colorInputs: sighted.colorInputs } },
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
      // mapped denial sentences, which name the fix rather than the code (workspace-code-dictionary.ts:397, :404).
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

    // Nothing this walk does is allowed to write outside three places: the dictionary routes it is about, the
    // row path it probes for a missing verb, and the project open/close the preview needs to change pages.
    assert(otherWrites.length === 0,
      `writes this walk cannot name: ${JSON.stringify(otherWrites.map((entry) => `${entry.method} ${pathOf(entry)} @${entry.scenario}`))}`);
    assert(sessionWrites.every((entry) => SESSION_WRITE.test(pathOf(entry))),
      `unexpected session writes: ${JSON.stringify(sessionWrites.map((entry) => pathOf(entry)))}`);
    assert(authRequests.every((entry) => /\/preview\/(login|logout)$/.test(pathOf(entry))),
      `auth bucket drifted: ${JSON.stringify(authRequests.map((entry) => pathOf(entry)))}`);
    // The blast radius: the walk's own identifiers leave the dictionary routes and go nowhere else.
    const needles = [CODE_ID, PLANT_ID, REFUSED_ID, CODE_NAME, VALUE_TEXT];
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
    await capture(page, "06b-final-workspace-state");

    report.scope = scope;
    report.codesWrites = codesPosts();
    report.verbProbes = verbProbes.map((entry) => ({
      method: entry.method, path: pathOf(entry), scenario: entry.scenario,
      status: entry.response?.status ?? null, code: entry.response?.json?.code ?? null,
    }));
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
      // failing instead - the contract is six named scenarios, spelled with the two statuses the register sync
      // accepts (scenario-register-row-sync.mjs:436) so even a red artifact stays readable by it.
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
      // Every 4xx this walk wants is a refusal it asserted: three verbs with no route (scenario 05) and the
      // viewer's create (scenario 06). Anything else stays unexplained and reddens the attribution.
      const claims = [
        {
          scenario: "05",
          reason: "PUT on the catalogue row path has no route (404 ROUTE_NOT_FOUND), which is why parity rows 131-133 stay GAP",
          urlPath: ROW_PATH_B,
          status: 404,
          count: 1,
        },
        {
          scenario: "05",
          reason: "PATCH on the catalogue row path has no route (404 ROUTE_NOT_FOUND), which is why parity rows 131-133 stay GAP",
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
      // recorded as one instead of thrown here. witness-boot.mjs:147-151 says the report must be stamped on every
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
