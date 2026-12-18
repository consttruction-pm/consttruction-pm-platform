// CB-45: repair the drifted source coordinates in help-topic-verdicts.tsv, one reviewed decision at a time.
//
// The census (register-coordinate-drift.mjs) says a coordinate no longer holds what the row claims; it does not say
// where the content went. Each relocation below was measured, not guessed, under one of three recorded bases:
//
//   contentshift        git blame gives the commit that authored the register line - or, when the row's own prose
//                       names a commit ("on main 462856311"), that named tree, because the coordinates were written
//                       against it and blame's later edit shows a different line at the same number. The cited span in
//                       that commit is a content signature; the signature is slid over the current file and accepted
//                       only when a contiguous run of the old lines still sits together. A single-line cite is only
//                       relocatable when that line is the file's one occurrence of a distinctive shape, and a comment
//                       line never qualifies: prose travels on its own and would "prove" a move the cited code never
//                       made. The comparison runs on the non-blank projection of both files, because a block that
//                       gained or lost a blank line inside still describes the same code, and a blank-sensitive match
//                       on one side alone reported every such region as truncated. The END of a span is anchored the
//                       same way, from the old last line, so a region that grew internally keeps its real boundaries.
//   contentshift-rigid  start relocated by a surviving run, authored span length preserved (the old last line was not
//                       distinctive enough to re-find).
//   read                the relocated content and the clause's stated symbol disagree, or the signature was too weak to
//                       trust, so the symbol was located by name and the line read. Why is in note.
//
// What is deliberately NOT touched is part of the record. Two kinds of refusal are carried as data, not prose:
// historical cites (row 104's "Old anchors ... no longer describe" text quotes a value that was already superseded,
// so the number is the finding) and measured-unchanged cites, listed in DISCLOSES below, each of which re-checks the
// boundary lines the content was found on. The per-run summary prints the counts; no number is repeated here, so a
// later repair round cannot leave this comment describing a table it no longer holds.
//
// One measured case is neither a move nor an unchanged cite: a block whose authored lines are still contiguous but
// whose last line now sits above the cited end (blank lines were removed inside it). The end is a claim like any
// other, so those coordinates are rewritten to the measured boundary rather than disclosed as correct.
//
// Usage: node topic-coordinate-repair.mjs <repo-root> [--check|--apply] [--emit <covered.tsv>]
// --check (default) re-measures every decision against the working tree and writes nothing.
// Two decisions that spell one coordinate at different lengths are refused before anything is written; the generator
// keeps the minimal token, which rewrites the digits and leaves the sentence's own wording alone.
import { readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import path from "node:path";

const repo = path.resolve(process.argv[2] || ".").replace(/\\/g, "/");
const mode = process.argv.includes("--apply") ? "apply" : "check";
const REG = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv";

const raw = readFileSync(path.join(repo, REG), "latin1");
const EOL = raw.indexOf("\r\n") >= 0 ? "\r\n" : "\n";
const lines = raw.split(/\r?\n/);
const EV = lines[0].split("\t").indexOf("evidence");
const cell = (row) => (lines[row - 1] || "").split("\t")[EV] || "";

const WA = "apps/web/src/workspace-administration.ts";
const SH = "apps/web/src/workspace-desktop-shell.ts";
const VG = "apps/web/src/workspace-view.ts";
const MN = "apps/web/src/main.ts";
const AD = "apps/web/src/workspace-activity-details.ts";
const WC = "apps/web/src/workspace-codes.ts";
const WF = "apps/web/src/workspace-formats.ts";
const TR = "apps/web/src/workspace-toolbar-registry.ts";
const SHT = "apps/web/src/workspace-desktop-shell.test.ts";
const VGT = "apps/web/src/workspace-view.test.ts";
const WET = "apps/web/src/workspace-administration.test.ts";
const PLR = "src/construction_pm/http/project_lifecycle_routes.py";
const PLC = "src/construction_pm/application/project_lifecycle.py";
const AA = "src/construction_pm/administration_api.py";
const AAP = "src/construction_pm/administration_application.py";
const AP = "src/construction_pm/administration_persistence.py";
const UD = "src/construction_pm/user_directory.py";
const SP = "src/construction_pm/security_profiles.py";
const PG = "src/construction_pm/privilege_gates.py";
const OBS = "src/construction_pm/p6_obs_repository.py";
const PCA = "src/construction_pm/p6_code_api.py";
const PBA = "src/construction_pm/p6_baseline_api.py";
const WRP = "src/construction_pm/backend_p0/workspace_read_provider.py";
const PC = "src/construction_pm/http/production_composition.py";
const WS = "src/construction_pm/http/wsgi.py";
const SHC = "apps/web/src/workspace-shell-catalog.ts";
const PR = "apps/web/src/workspace-presentation.ts";

const fileCache = new Map();
function bodyOf(rel) {
  if (!fileCache.has(rel)) {
    try { fileCache.set(rel, readFileSync(path.join(repo, rel), "latin1").split(/\r?\n/)); }
    catch { fileCache.set(rel, null); }
  }
  return fileCache.get(rel);
}
const trim = (s) => (s || "").replace(/\s+/g, " ").trim();
const norm = (s) => (s || "").replace(/\s+/g, "");
// ":48" must not match inside ":48,128" or ":148"; a bare "workspace-view.ts:5492" must not match inside the
// directory-qualified spelling of the same coordinate, or the qualified decision would consume it first.
function hitsOf(hay, needle) {
  const hits = [];
  // An empty needle is not "found everywhere": String.indexOf("", i) clamps to the end of the string and returns it,
  // so the scan below would advance no further and never terminate. A disclosure entry has no "from" token, and that
  // is exactly the case that reaches here with an empty needle.
  if (!needle) return hits;
  let i = hay.indexOf(needle);
  while (i >= 0) {
    const before = i === 0 ? "" : hay[i - 1];
    const next = hay.slice(i + needle.length, i + needle.length + 3);
    const okLeft = !before || !/[0-9A-Za-z._/-]/.test(before);
    const okRight = !/^[0-9]/.test(next) && !/^[-–]/.test(next) && !/^,\s*[0-9]/.test(next);
    if (okLeft && okRight) hits.push(i);
    i = hay.indexOf(needle, i + 1);
  }
  return hits;
}

// A register sentence may quote a coordinate precisely BECAUSE it is stale: "Old anchors X and Y no longer
// describe the menu" is a claim about the old numbers, and renumbering it makes the row assert the opposite
// of what the evidence shows. Such a coordinate belongs to the disclosure leg (re-measure, leave the number alone),
// never to the rewrite leg, so the rewrite leg refuses it here instead of discovering it in the next census.
const STALE_CLAIM = /\bold anchors?\b|\bformer anchors?\b|\bno longer (?:describe|describes|match|matches|reflect|reflects)\b|\bhistorical mention\b/i;
function staleClauseOf(c, at) {
  const re = new RegExp(STALE_CLAIM.source, "gi");
  let m;
  while ((m = re.exec(c))) {
    // Sentence bounds, deliberately rough: the previous period followed by whitespace, and the next one. A "pp."
    // reference has no space after its period, so it does not end the sentence, and a wrong bound can only widen
    // the refusal - never narrow it.
    let s = 0;
    for (let i = m.index - 1; i > 0; i--) if (c[i] === "." && /\s/.test(c[i + 1])) { s = i + 2; break; }
    let e = c.length;
    for (let i = m.index; i < c.length; i++) if (c[i] === "." && (i + 1 === c.length || /\s/.test(c[i + 1]))) { e = i + 1; break; }
    if (at >= s && at < e) return c.slice(s, e).replace(/\s+/g, " ").trim().slice(0, 90);
  }
  return "";
}

function replaceHits(hay, from, to) {
  const hs = hitsOf(hay, from);
  let out = "", at = 0;
  for (const h of hs) { out += hay.slice(at, h) + to; at = h + from.length; }
  return out + hay.slice(at);
}

// DECISIONS - one entry per relocated coordinate; checks re-measure the claim on the current tree.
const DECISIONS = [
  { row: 2, from: ":848-856 tab list", to: ":39-53 tab list", file: WA, checks: [[39, "export type AdminTab ="], [53, "\"audit\""]], basis: "read", note: "the AdminTab union is the tab list" },
  { row: 8, from: "src/construction_pm/application/project_lifecycle.py:84-86", to: "src/construction_pm/application/project_lifecycle.py:100-102", file: PLC, checks: [[100, "default_activity_type: str = \"Task Dependent\""], [102, "default_duration_type: str = \"Fixed Dura"]], basis: "contentshift", note: "" },
  { row: 11, from: ":193", to: ":192", file: WF, checks: [[192, "export function formatWorkQuantity("]], basis: "read", note: "formatWorkQuantity is the only such declaration" },
  { row: 11, from: "apps/web/src/workspace-administration.ts:35-45", to: "apps/web/src/workspace-administration.ts:39-53", file: WA, checks: [[39, "export type AdminTab ="], [53, "\"audit\""]], basis: "read", note: "clause says AdminTab has no Time Periods tab" },
  { row: 11, from: "apps/web/src/workspace-view.ts:5492-5522", to: "apps/web/src/workspace-view.ts:5842-5872", file: VG, checks: [[5842, "const formatted = formatDurationQuantity("], [5872, "formatDurationQuantity(value, storedTimeUnit(s"]], basis: "contentshift", note: "signature slid to 5842-5872 [baseline: main 462856311, the commit this row names, not the blame commit]" },
  { row: 11, from: "workspace-formats.ts:182,193", to: "workspace-formats.ts:182,192", file: WF, checks: [[182, "export function formatDurationQuantity("], [192, "export function formatWorkQuantity("]], basis: "read", note: "" },
  { row: 11, from: "workspace-view.ts:5492-5522", to: "workspace-view.ts:5842-5872", file: VG, checks: [[5842, "const formatted = formatDurationQuantity("], [5872, "formatDurationQuantity(value, storedTimeUnit(s"]], basis: "contentshift", note: "signature slid to 5842-5872 [baseline: main 462856311, the commit this row names, not the blame commit]" },
  { row: 12, from: ":1172-1179", to: ":1755-1762", file: SH, checks: [[1755, "// Help v26 documents Local Help"], [1762, "// second help path to keep in step."]], basis: "read", note: "the reasoning comment" },
  { row: 12, from: ":211", to: ":428", file: WA, checks: [[428, "export function parsePreferences(value: unknow"]], basis: "contentshift", note: "signature slid to 428 [baseline: main 462856311, the commit this row names, not the blame commit]" },
  { row: 12, from: ":2831", to: ":5017", file: WA, checks: [[5017, "function renderPreferences(): string {"]], basis: "contentshift", note: "signature slid to 5017 [baseline: main 462856311, the commit this row names, not the blame commit]" },
  { row: 12, from: "apps/web/src/workspace-administration.ts:49-66", to: "apps/web/src/workspace-administration.ts:148-169", file: WA, checks: [[148, "export type AdminPreferences = {"], [169, "}"]], basis: "read", note: "clause names the AdminPreferences record; the relocated old line is a union member" },
  { row: 12, from: "apps/web/src/workspace-desktop-shell.ts:1180-1181", to: "apps/web/src/workspace-desktop-shell.ts:1763-1764", file: SH, checks: [[1763, "id: \"help.local\""], [1764, "id: \"help.online\""]], basis: "read", note: "the two help menu rows the clause quotes" },
  { row: 13, from: "apps/web/src/workspace-administration.ts:35-45", to: "apps/web/src/workspace-administration.ts:39-53", file: WA, checks: [[39, "export type AdminTab ="], [53, "\"audit\""]], basis: "read", note: "clause says AdminTab" },
  { row: 14, from: ":128 the Units of Measure tab entry", to: ":319 the Units of Measure tab entry", file: AP, checks: [[319, "\"code\": \"unit_of_measure\""]], basis: "read", note: "the dictionary-code entry names the tab" },
  { row: 14, from: "src/construction_pm/administration_api.py:58,548", to: "src/construction_pm/administration_api.py:76,1700", file: AA, checks: [[76, "DICTIONARY_WRITE_PRIVILEGE"], [1700, "def _require_category_write("]], basis: "read", note: "clause names both symbols" },
  { row: 14, from: "src/construction_pm/administration_persistence.py:48 DICTIONARY_CODES", to: "src/construction_pm/administration_persistence.py:230 DICTIONARY_CODES", file: AP, checks: [[230, "DICTIONARY_CODES = ("]], basis: "read", note: "line 48 is a comment in both the authored and the current tree" },
  { row: 14, from: "src/construction_pm/security_privileges.py:151", to: "src/construction_pm/security_privileges.py:155", file: "src/construction_pm/security_privileges.py", checks: [[155, "\"Create, modify and remove the categories data"]], basis: "contentshift", note: "signature slid to 155 [baseline: main 03b3488cd, the commit this row names, not the blame commit]" },
  { row: 15, from: ":1383 'category writes", to: ":1864 'category writes", file: WET, checks: [[1864, "const renamed = await renameWbsCategory("]], basis: "read", note: "the rename step inside that test" },
  { row: 15, from: "administration_persistence.py:432", to: "administration_persistence.py:788", file: AP, checks: [[788, "def sibling_key("]], basis: "read", note: "clause names sibling_key" },
  { row: 15, from: "apps/web/src/workspace-administration.test.ts:1353", to: "apps/web/src/workspace-administration.test.ts:1769", file: WET, checks: [[1769, "category writes move values"]], basis: "read", note: "the quoted title occurs once; 1353 never held it" },
  { row: 16, from: "administration_persistence.py:293,325", to: "administration_persistence.py:56,484", file: AP, checks: [[56, "\"unit_of_measure\": \"day\","], [484, "unit_of_measure: str = PREFERENCE_DEFAULTS[\"unit_of_measure\"]"]], basis: "read", note: "the single preferences string is the default unit" },
  { row: 16, from: "src/construction_pm/administration_persistence.py:48,128", to: "src/construction_pm/administration_persistence.py:230,319", file: AP, checks: [[230, "DICTIONARY_CODES = ("], [319, "\"code\": \"unit_of_measure\""]], basis: "read", note: "" },
  { row: 16, from: "src/construction_pm/administration_persistence.py:650-651", to: "src/construction_pm/administration_persistence.py:1182-1183", file: AP, checks: [[1182, "\"unit_of_measure\": ("], [1183, "ReferenceSource(\"p6_resource_master\", \"unit_of_measure\""]], basis: "read", note: "REFERENCE_SOURCES entry" },
  { row: 18, from: ":1450-1496", to: ":1470-1495", file: AP, checks: [[1472, ") -> tuple[AdminCurrency, ...]: ..."], [1474, "def read_currency("]], basis: "read", note: "the currency store CRUD block; its only unique line is the tuple[AdminCurrency] return stub, and it ends on the blank before def update_currency" },
  { row: 18, from: "src/construction_pm/administration_persistence.py:816-832", to: "src/construction_pm/administration_persistence.py:836-852", file: AP, checks: [[836, "class AdminCurrency:"], [849, "negative_format: str = \"minus\""]], basis: "read", note: "816-832 is the guide comment and the CURRENCY_* constants; the record the clause names is the dataclass that starts at 836. Spelled with the path, not as a bare \":816-832\": the cell glues this coordinate to \"administration_persistence.py\", and hitsOf refuses a needle whose left neighbour is a filename character so a colon-led token here would match nothing" },
  { row: 18, from: ":826-829", to: ":846-849", file: AP, checks: [[846, "decimal_separator: str = \".\""], [849, "negative_format: str = \"minus\""]], basis: "read", note: "the appearance defaults the clause enumerates; moved with the currency block, so the disclosure that called them unchanged no longer holds" },
  { row: 18, from: ":4903 the [data-admin-currency-row]", to: ":5261 the [data-admin-currency-row]", file: WA, checks: [[5261, "data-admin-currency-row"]], basis: "read", note: "" },
  { row: 18, from: ":797", to: ":909", file: AAP, checks: [[909, "def currency_conversion("]], basis: "contentshift", note: "signature slid to 909" },
  { row: 18, from: "apps/web/src/workspace-administration.ts:4620", to: "apps/web/src/workspace-administration.ts:4978", file: WA, checks: [[4978, "[\"currencies\", \"Currencies\", \""]], basis: "contentshift", note: "" },
  { row: 18, from: "src/construction_pm/administration_api.py:462-607", to: "src/construction_pm/administration_api.py:573-718", file: AA, checks: [[573, "def currencies("], [718, "# --------------------------------------"]], basis: "contentshift", note: "" },
  { row: 18, from: "src/construction_pm/administration_api.py:55", to: "src/construction_pm/administration_api.py:939", file: AA, checks: [[939, "def _require_currency_write("]], basis: "read", note: "clause names _require_currency_write" },
  { row: 18, from: "src/construction_pm/administration_application.py:606-852", to: "src/construction_pm/administration_application.py:718-963", file: AAP, checks: [[718, "def currencies("], [963, "# --------------------------------------"]], basis: "contentshift", note: "" },
  { row: 19, from: "apps/web/src/workspace-desktop-shell.ts:1159", to: "apps/web/src/workspace-desktop-shell.ts:1742", file: SH, checks: [[1742, "id: \"admin.currencies\""]], basis: "read", note: "clause says the menu row is enabled; the relocated old line is a hot-keys comment" },
  { row: 20, from: ":656-694", to: ":768-805", file: AAP, checks: [[768, "def update_currency("], [805, ")"]], basis: "contentshift", note: "signature slid to 768-805" },
  { row: 20, from: ":712-713", to: ":824-825", file: AAP, checks: [[824, "if target.is_base:"], [825, "raise AdministrationPersistenceError(\"ADMIN_CU"]], basis: "contentshift", note: "signature slid to 824-825" },
  { row: 20, from: "src/construction_pm/administration_application.py:695-733", to: "src/construction_pm/administration_application.py:807-844", file: AAP, checks: [[807, "def delete_currency("], [844, "}"]], basis: "contentshift", note: "" },
  { row: 21, from: "apps/web/src/workspace-administration.ts:583-631", to: "apps/web/src/workspace-administration.ts:670-803", file: WA, checks: [[670, "if (!transport.put) return localError(\"TRANSPO"], [803, "adminPath(context, \"/permission-matrix\")"]], basis: "contentshift", note: "" },
  { row: 21, from: "src/construction_pm/http/project_lifecycle_routes.py:1527-1605", to: "src/construction_pm/http/project_lifecycle_routes.py:2569-2652", file: PLR, checks: [[2569, 'if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/financial-periods"):'], [2652, '400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid"']], basis: "read", note: "the clause names list, read and single create: the GET list branch opens at 2569 and the POST create branch ends at 2652" },
  { row: 22, from: "apps/web/src/workspace-administration.ts:631", to: "apps/web/src/workspace-administration.ts:411", file: WA, checks: [[411, "/p6/financial-periods"]], basis: "read", note: "the client builds the period path here; 803 is the permission-matrix call" },
  { row: 22, from: "src/construction_pm/http/project_lifecycle_routes.py:1436-1439", to: "src/construction_pm/http/project_lifecycle_routes.py:2614-2617", file: PLR, checks: [[2614, 'if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/financial-periods"):']], basis: "read", note: "the POST create branch the clause names; 2614 is unique, the branch head runs to the project_id split at 2617" },
  { row: 23, from: "apps/web/src/workspace-administration.ts:3398 renderPeriods", to: "apps/web/src/workspace-administration.ts:5947 renderPeriods", file: WA, checks: [[5947, "function renderPeriods(): string {"]], basis: "read", note: "" },
  { row: 23, from: "src/construction_pm/http/project_lifecycle_routes.py:1572-1605", to: "src/construction_pm/http/project_lifecycle_routes.py:2614-2652", file: PLR, checks: [[2614, 'if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/financial-periods"):'], [2652, '400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid"']], basis: "read", note: "the single-period POST branch the clause says origin/main has, from its guard through its last refusal" },
  { row: 23, from: "src/construction_pm/http/project_lifecycle_routes.py:1580-1639", to: "src/construction_pm/http/project_lifecycle_routes.py:2657-2711", file: PLR, checks: [[2660, 'and path.endswith("/p6/financial-periods/batch")'], [2696, "result = self._p6_financial_period_api.batch_create("], [2711, '409, code, "error.p6.financial_period.overlapping"']], basis: "read", note: "the batch route, from the path guard through the collision refusal the clause describes" },
  { row: 23, from: "src/construction_pm/p6_financial_period_api.py:117", to: "src/construction_pm/p6_financial_period_api.py:149-164", file: "src/construction_pm/p6_financial_period_api.py", checks: [[149, "def batch_create("], [164, "stored = self.service.create_batch(scope, request)"]], basis: "read", note: "create_batch over save_many is this method; :117 is a dto field" },
  { row: 23, from: "src/construction_pm/privilege_gates.py:413-417", to: "src/construction_pm/privilege_gates.py:489-494", file: PG, checks: [[489, "_rule("], [490, "\"financial-periods\","], [493, "/p6/financial-periods[...]"]], basis: "read", note: "the financial-periods gate rule the clause cites; 473-477 is the calendars rule" },
  { row: 24, from: "apps/web/src/workspace-administration.ts:3398 renderPeriods", to: "apps/web/src/workspace-administration.ts:5947 renderPeriods", file: WA, checks: [[5947, "function renderPeriods(): string {"]], basis: "read", note: "" },
  { row: 24, from: "src/construction_pm/http/project_lifecycle_routes.py:1527-1605", to: "src/construction_pm/http/project_lifecycle_routes.py:2569-2652", file: PLR, checks: [[2569, 'if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/financial-periods"):'], [2652, '400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid"']], basis: "read", note: "row 24 says origin/main exposes GET list, GET one and POST only; those three branches occupy 2569-2652" },
  { row: 25, from: "apps/web/src/workspace-administration.ts:3264", to: "apps/web/src/workspace-administration.ts:5477", file: WA, checks: [[5477, "function renderUsers(): string {"]], basis: "read", note: "clause names renderUsers" },
  { row: 25, from: "src/construction_pm/security_profiles.py:1131 set_module_access", to: "src/construction_pm/security_profiles.py:1132 set_module_access", file: SP, checks: [[1132, "def set_module_access("]], basis: "read", note: "1131 is blank; the store method is at 1132" },
  { row: 25, from: "src/construction_pm/user_directory.py:917 set_modules", to: "src/construction_pm/user_directory.py:1072 set_modules", file: UD, checks: [[1072, "def set_modules("]], basis: "read", note: "" },
  { row: 26, from: "apps/web/src/workspace-desktop-shell.ts:1155", to: "apps/web/src/workspace-desktop-shell.ts:1608", file: SH, checks: [[1608, "// runs an existing command or opens an existi"]], basis: "contentshift", note: "" },
  { row: 26, from: "src/construction_pm/privilege_gates.py:256", to: "src/construction_pm/privilege_gates.py:317", file: PG, checks: [[317, "GATE_RULES: tuple[_Rule, ...] = ("]], basis: "read", note: "the sentence names GATE_RULES; :264 is one privilege key inside the mapping above it" },
  { row: 27, from: "enforced at :211", to: "enforced at :402", file: AP, checks: [[402, "if depth > MAX_CATEGORY_DEPTH:"]], basis: "read", note: "" },
  { row: 27, from: "src/construction_pm/administration_persistence.py:177", to: "src/construction_pm/administration_persistence.py:368", file: AP, checks: [[368, "MAX_CATEGORY_DEPTH = 8"]], basis: "read", note: "clause names MAX_CATEGORY_DEPTH" },
  { row: 27, from: "src/construction_pm/p6_code_repository.py:15-27", to: "src/construction_pm/p6_code_repository.py:15-25", file: "src/construction_pm/p6_code_repository.py", checks: [[15, "class P6CodeValue:"], [25, "raise P6CodePersistenceError(\"INVALID_DESCRIPT"]], basis: "contentshift", note: "block still starts at the cited line; its last authored line measures at 25" },
  { row: 27, from: "src/construction_pm/p6_obs_repository.py:44-51", to: "src/construction_pm/p6_obs_repository.py:44-52", file: OBS, checks: [[44, "if self.parent_obs_id is not None:"], [52, "raise P6OBSPersistenceError(\"OBS_SELF_PARENT\")"]], basis: "read", note: "the clause names the self-parent refusal, which is the raise on line 52" },
  { row: 28, from: "src/construction_pm/p6_code_api.py:95-132", to: "src/construction_pm/p6_code_api.py:101-130", file: PCA, checks: [[101, "def create("], [129, "check_count(\"activity_codes_per_project\", total)"], [130, "return _code_dto(self.service.save(definition))"]], basis: "read", note: "P6CodeAPI.create runs the count check on these lines; the refusal code itself lives in p6_data_limits.py:161" },
  { row: 29, from: "src/construction_pm/p6_baseline_api.py:57-60", to: "src/construction_pm/p6_baseline_api.py:58-60", file: PBA, checks: [[58, "service: P6BaselineApplicationService"], [60, "# G57530-01"]], basis: "contentshift", note: "" },
  { row: 29, from: "src/construction_pm/p6_baseline_api.py:57-79", to: "src/construction_pm/p6_baseline_api.py:58-79", file: PBA, checks: [[58, "service: P6BaselineApplicationService"], [79, ").check_count(\"baselines_per_project\", t"]], basis: "contentshift", note: "" },
  { row: 30, from: ":273", to: ":289", file: PLC, checks: [[289, "def normalize_default_percent_complete_type("]], basis: "read", note: "the normalizer" },
  { row: 30, from: ":474", to: ":499", file: WRP, checks: [[499, "\"percent_complete_technique\": node.percent_complete_technique.value,"]], basis: "read", note: "" },
  { row: 30, from: ":807", to: ":969", file: PLC, checks: [[969, "default_percent_complete_type=normalize_default_percent_complete_type("]], basis: "read", note: "the create-path write; a second call site is 1299" },
  { row: 30, from: "src/construction_pm/application/project_lifecycle.py:85", to: "src/construction_pm/application/project_lifecycle.py:101", file: PLC, checks: [[101, "default_percent_complete_type: str = \"DURATION"]], basis: "contentshift", note: "" },
  { row: 30, from: "src/construction_pm/backend_p0/workspace_read_provider.py:462", to: "src/construction_pm/backend_p0/workspace_read_provider.py:487", file: WRP, checks: [[487, "if node.percent_complete_technique is PercentC"]], basis: "contentshift", note: "" },
  { row: 30, from: "src/construction_pm/http/project_lifecycle_routes.py:2612-2646", to: "src/construction_pm/http/project_lifecycle_routes.py:3503-3537", file: PLR, checks: [[3503, "try:"], [3537, "mode=mode,"]], basis: "contentshift-rigid", note: "" },
  { row: 55, from: "apps/web/src/workspace-administration.ts:28-37", to: "apps/web/src/workspace-administration.ts:148-169", file: WA, checks: [[148, "export type AdminPreferences = {"], [169, "};"]], basis: "contentshift", note: "" },
  { row: 59, from: "src/construction_pm/http/project_lifecycle_routes.py:6610-6672", to: "src/construction_pm/http/project_lifecycle_routes.py:9483-9504", file: PLR, checks: [[9483, "if method == \"POST\""], [9504, "bucket = P6ResourceSpreadBucket("]], basis: "read", note: "resource-spread route; 6610 was the dictionary-entry block" },
  { row: 60, from: "src/construction_pm/http/project_lifecycle_routes.py:6610-6672", to: "src/construction_pm/http/project_lifecycle_routes.py:9483-9504", file: PLR, checks: [[9483, "if method == \"POST\""], [9504, "bucket = P6ResourceSpreadBucket("]], basis: "read", note: "" },
  { row: 62, from: "src/construction_pm/http/project_lifecycle_routes.py:6610-6672", to: "src/construction_pm/http/project_lifecycle_routes.py:9483-9504", file: PLR, checks: [[9483, "if method == \"POST\""], [9504, "bucket = P6ResourceSpreadBucket("]], basis: "read", note: "" },
  { row: 64, from: "apps/web/src/workspace-administration.ts:28-37", to: "apps/web/src/workspace-administration.ts:148-169", file: WA, checks: [[148, "export type AdminPreferences = {"], [169, "};"]], basis: "contentshift", note: "" },
  { row: 65, from: "src/construction_pm/http/project_lifecycle_routes.py:6610-6672", to: "src/construction_pm/http/project_lifecycle_routes.py:9483-9504", file: PLR, checks: [[9483, "if method == \"POST\""], [9504, "bucket = P6ResourceSpreadBucket("]], basis: "read", note: "" },
  { row: 70, from: "apps/web/src/workspace-activity-details.ts:241,1553", to: "apps/web/src/workspace-activity-details.ts:241,1574", file: AD, checks: [[241, "{ id: \"funding\""], [1574, "case \"funding\":"]], basis: "read", note: "the tab entry still sits on 241; the funding render moved to the case label" },
  { row: 79, from: "apps/web/src/workspace-activity-details.ts:34,773", to: "apps/web/src/workspace-activity-details.ts:34,794", file: AD, checks: [[34, "CONSTRAINT_TYPES,"], [794, "const options = CONSTRAINT_TYPES"]], basis: "read", note: "773 was blank in the authored tree, so the second number never pointed at the render" },
  { row: 82, from: "apps/web/src/workspace-presentation.ts:119,310,691", to: "apps/web/src/workspace-presentation.ts:129,394,831", file: PR, checks: [[129, "lineNumbers: boolean;"], [394, "lineNumbers: false,"], [831, "lineNumbers: boolean(tableInput.lineNumbers"]], basis: "read", note: "the type field, the default, and the coercion the table reads" },
  { row: 87, from: "apps/web/src/workspace-desktop-shell.test.ts:932", to: "apps/web/src/workspace-desktop-shell.test.ts:1342", file: SHT, checks: [[1342, "assert.ok(group.items.length > 0, `${group.id}"]], basis: "contentshift", note: "" },
  { row: 89, from: "apps/web/src/main.ts:202,2363-2364", to: "apps/web/src/main.ts:402,3253-3254", file: MN, checks: [[402, "undo: LayoutDefinition[];"], [3253, "case \"edit.undo\":"], [3254, "void undoLayout();"]], basis: "read", note: "the stack field and the dispatch pair the clause names" },
  { row: 93, from: "apps/web/src/workspace-desktop-shell.ts:389,799", to: "apps/web/src/workspace-desktop-shell.ts:763,1342", file: SH, checks: [[763, "fillDown: { en: \"Fill Down needs editable table cells"], [1342, "{ id: \"edit.fill-down\""]], basis: "read", note: "the recorded reason string and the menu row" },
  { row: 94, from: "apps/web/src/workspace-activity-details.ts:92-108,888-900", to: "apps/web/src/workspace-activity-details.ts:92-108,922", file: AD, checks: [[92, "{ id: \"general\""], [922, "\"Description\""]], basis: "read", note: "888-900 is the suspend block; the rendered description field is the claim" },
  { row: 94, from: "apps/web/src/workspace-desktop-shell.ts:2602", to: "apps/web/src/workspace-desktop-shell.ts:4217", file: SH, checks: [[4217, "[contenteditable=true"]], basis: "read", note: "the input-focus guard" },
  { row: 98, from: "apps/web/src/workspace-desktop-shell.ts:1060-1100", to: "apps/web/src/workspace-desktop-shell.ts:1724-1769", file: SH, checks: [[1724, "// the same workspace; they simply do not see"], [1769, "// menu model, the DOM and the keydown h"]], basis: "contentshift", note: "" },
  { row: 100, from: ":1315", to: ":1366", file: PC, checks: [[1366, "dissolve_routes,"]], basis: "read", note: "the mount-list entry dissolve_routes, occurs exactly once, at 1366; the assignment build_dissolve_routes( is 1307 and is a different cite" },
  { row: 100, from: "src/construction_pm/http/production_composition.py:1263", to: "src/construction_pm/http/production_composition.py:1307", file: PC, checks: [[1307, "dissolve_routes = build_dissolve_routes("]], basis: "contentshift", note: "" },
  { row: 100, from: "src/construction_pm/http/wsgi.py:163-171", to: "src/construction_pm/http/wsgi.py:172-180", file: WS, checks: [[172, "for routes in self._extra_routes:"], [180, "return response"]], basis: "contentshift-rigid", note: "" },
  { row: 104, from: ":957-999 assign_global_profile", to: ":1106-1177 assign_global_profile", file: UD, checks: [[1106, "def assign_profile("], [1120, "service.assign_global_profile("], [1157, "service.unassign_project_profile("]], basis: "read", note: "the service calls now sit inside assign_profile/unassign_profile" },
  { row: 104, from: "admin.categories :1157", to: "admin.categories :1740", file: SH, checks: [[1740, "id: \"admin.categories\""]], basis: "read", note: "" },
  { row: 104, from: "admin.currencies :1159", to: "admin.currencies :1742", file: SH, checks: [[1742, "id: \"admin.currencies\""]], basis: "read", note: "" },
  { row: 104, from: "admin.periods :1160", to: "admin.periods :1743", file: SH, checks: [[1743, "id: \"admin.periods\""]], basis: "read", note: "" },
  { row: 104, from: "admin.preferences :1150", to: "admin.preferences :1733", file: SH, checks: [[1733, "id: \"admin.preferences\""]], basis: "read", note: "" },
  { row: 104, from: "admin.security :1155", to: "admin.security :1738", file: SH, checks: [[1738, "id: \"admin.security\""]], basis: "read", note: "" },
  { row: 104, from: "admin.users :1154", to: "admin.users :1737", file: SH, checks: [[1737, "id: \"admin.users\""]], basis: "read", note: "" },
  { row: 104, from: "apps/web/src/workspace-administration.ts:3264", to: "apps/web/src/workspace-administration.ts:5477", file: WA, checks: [[5477, "function renderUsers(): string {"]], basis: "read", note: "clause names renderUsers" },
  { row: 104, from: "apps/web/src/workspace-desktop-shell.ts:1149-1162", to: "apps/web/src/workspace-desktop-shell.ts:1732-1745", file: SH, checks: [[1732, "id: \"admin.window\""], [1745, "id: \"admin.recovery\""]], basis: "read", note: "the administration menu block" },
  { row: 104, from: "project_lifecycle_routes.py:5597", to: "project_lifecycle_routes.py:7272", file: PLR, checks: [[7272, "profile_id = parts[1]"]], basis: "read", note: "" },
  { row: 104, from: "src/construction_pm/administration_persistence.py:288 AdministrationPreferences", to: "src/construction_pm/administration_persistence.py:480 AdministrationPreferences", file: AP, checks: [[480, "class AdministrationPreferences:"]], basis: "read", note: "" },
  { row: 104, from: "src/construction_pm/user_directory.py:226 project_profiles", to: "src/construction_pm/user_directory.py:248 project_profiles", file: UD, checks: [[248, "project_profiles"]], basis: "read", note: "" },
  { row: 105, from: "apps/web/src/workspace-desktop-shell.ts:1088-1096,1414-1421,2392", to: "apps/web/src/workspace-desktop-shell.ts:1750-1765,2109-2116,3096", file: SH, checks: [[1750, "id: \"help\""], [1765, "id: \"help.about\""], [2109, "{ id: \"shortcut.help\""], [2116, "{ id: \"shortcut.online-help\""], [3096, "command === \"help.about\""]], basis: "read", note: "menu block, catalogue rows, dispatch" },
  { row: 106, from: "apps/web/src/workspace-administration.ts:28-37", to: "apps/web/src/workspace-administration.ts:148-169", file: WA, checks: [[148, "export type AdminPreferences = {"], [169, "};"]], basis: "contentshift", note: "" },
  { row: 111, from: "src/construction_pm/http/project_lifecycle_routes.py:2874-2932", to: "src/construction_pm/http/project_lifecycle_routes.py:4642-4670", file: PLR, checks: [[4642, 'milestone_id = raw.get("milestone_id")'], [4670, "self._p6_wbs_master_api.replace_milestones("]], basis: "read", note: "the milestone record the clause calls a stored technique: its fields validate from 4642 and persist through replace_milestones at 4670" },
  { row: 112, from: "apps/web/src/main.ts:3888-3898", to: "apps/web/src/main.ts:4174-4184", file: MN, checks: [[4174, "|| patch.fontFamily !== undefined"], [4184, "if (patch.rowHeight !== undefined) table"]], basis: "contentshift", note: "" },
  { row: 112, from: "src/construction_pm/http/project_lifecycle_routes.py:2794-2996", to: "src/construction_pm/http/project_lifecycle_routes.py:4705-4719", file: PLR, checks: [[4709, "existing = self._p6_wbs_master_api.repository.get(scope, parts[0])"], [4714, "self._p6_wbs_master_api.update("]], basis: "read", note: "the WBS update route the clause names is the PATCH branch at 4705-4719, from the repository read through the update call" },
  { row: 114, from: "apps/web/src/workspace-presentation.ts:114-117,152,175,304-308", to: "apps/web/src/workspace-presentation.ts:124-127,162,251,388-392", file: PR, checks: [[124, "backgroundColor: string;"], [127, "rowHeightMode: \"keep\""], [162, "backgroundColor: string;"], [251, "rowHeight: number;"], [388, "backgroundColor: \"#ffffff\""], [392, "rowHeightMode: \"fixed\""]], basis: "read", note: "each number names a field of a different presentation record; 152/175 were blank-adjacent and are bound to the fields the clause lists" },
  { row: 115, from: "apps/web/src/main.ts:3956,3990", to: "apps/web/src/main.ts:6380,6414", file: MN, checks: [[6380, "aiTransport.delete"], [6414, "aiTransport.delete"]], basis: "read", note: "the reject and reassign delete requests" },
  { row: 117, from: "apps/web/src/workspace-codes.ts:203-242", to: "apps/web/src/workspace-codes.ts:303-341", file: WC, checks: [[303, "export async function createActivityCodeDefini"], [341, "return { ok: true, data: result.data };"]], basis: "contentshift", note: "" },
  { row: 117, from: "apps/web/src/workspace-codes.ts:245-290", to: "apps/web/src/workspace-codes.ts:325-369", file: WC, checks: [[325, "/** Attaches one existing code value to one ac"], [369, "}"]], basis: "contentshift", note: "" },
  { row: 117, from: "src/construction_pm/http/project_lifecycle_routes.py:7301-7336", to: "src/construction_pm/http/project_lifecycle_routes.py:7961-7996", file: PLR, checks: [[7961, "wanted = payload.get(\"consent_type\")"], [7996, "str(payload.get(\"entry_id\", \"\")),"]], basis: "contentshift", note: "" },
  { row: 118, from: "apps/web/src/workspace-codes.ts:203-242", to: "apps/web/src/workspace-codes.ts:303-341", file: WC, checks: [[303, "export async function createActivityCodeDefini"], [341, "return { ok: true, data: result.data };"]], basis: "contentshift", note: "" },
  { row: 118, from: "apps/web/src/workspace-codes.ts:245-266", to: "apps/web/src/workspace-codes.ts:325-346", file: WC, checks: [[325, "/** Attaches one existing code value to one ac"], [346, "* and values from activities\"). The remo"]], basis: "contentshift", note: "" },
  { row: 119, from: "apps/web/src/workspace-codes.ts:270-290", to: "apps/web/src/workspace-codes.ts:350-369", file: WC, checks: [[350, "export async function removeActivityCode("], [369, "}"]], basis: "contentshift", note: "" },
  { row: 120, from: "apps/web/src/workspace-codes.ts:203-242", to: "apps/web/src/workspace-codes.ts:303-341", file: WC, checks: [[303, "export async function createActivityCodeDefini"], [341, "return { ok: true, data: result.data };"]], basis: "contentshift", note: "" },
  { row: 120, from: "apps/web/src/workspace-codes.ts:70-120", to: "apps/web/src/workspace-codes.ts:73-130", file: WC, checks: [[73, "export function parseP6CodeDefinitions(value:"], [130, "*/"]], basis: "contentshift", note: "" },
  { row: 121, from: "apps/web/src/workspace-codes.ts:203-242", to: "apps/web/src/workspace-codes.ts:303-341", file: WC, checks: [[303, "export async function createActivityCodeDefini"], [341, "return { ok: true, data: result.data };"]], basis: "contentshift", note: "" },
  { row: 121, from: "src/construction_pm/http/project_lifecycle_routes.py:7333-7336", to: "src/construction_pm/http/project_lifecycle_routes.py:7993-7996", file: PLR, checks: [[7993, "self._administration_api.create_dictionary_ent"], [7996, "str(payload.get(\"entry_id\", \"\")),"]], basis: "contentshift", note: "" },
  { row: 122, from: "apps/web/src/workspace-codes.ts:203-242", to: "apps/web/src/workspace-codes.ts:303-341", file: WC, checks: [[303, "export async function createActivityCodeDefini"], [341, "return { ok: true, data: result.data };"]], basis: "contentshift", note: "" },
  { row: 122, from: "src/construction_pm/http/project_lifecycle_routes.py:7301-7336", to: "src/construction_pm/http/project_lifecycle_routes.py:7961-7996", file: PLR, checks: [[7961, "wanted = payload.get(\"consent_type\")"], [7996, "str(payload.get(\"entry_id\", \"\")),"]], basis: "contentshift", note: "" },
  { row: 125, from: "apps/web/src/workspace-codes.ts:203-242", to: "apps/web/src/workspace-codes.ts:303-341", file: WC, checks: [[303, "export async function createActivityCodeDefini"], [341, "return { ok: true, data: result.data };"]], basis: "contentshift", note: "" },
  { row: 125, from: "src/construction_pm/http/project_lifecycle_routes.py:7301-7336", to: "src/construction_pm/http/project_lifecycle_routes.py:7961-7996", file: PLR, checks: [[7961, "wanted = payload.get(\"consent_type\")"], [7996, "str(payload.get(\"entry_id\", \"\")),"]], basis: "contentshift", note: "" },
  { row: 127, from: "apps/web/src/workspace-codes.ts:203-242", to: "apps/web/src/workspace-codes.ts:303-341", file: WC, checks: [[303, "export async function createActivityCodeDefini"], [341, "return { ok: true, data: result.data };"]], basis: "contentshift", note: "" },
  { row: 128, from: "apps/web/src/workspace-codes.ts:203-242", to: "apps/web/src/workspace-codes.ts:303-341", file: WC, checks: [[303, "export async function createActivityCodeDefini"], [341, "return { ok: true, data: result.data };"]], basis: "contentshift", note: "" },
  { row: 128, from: "src/construction_pm/http/project_lifecycle_routes.py:7301-7336", to: "src/construction_pm/http/project_lifecycle_routes.py:7961-7996", file: PLR, checks: [[7961, "wanted = payload.get(\"consent_type\")"], [7996, "str(payload.get(\"entry_id\", \"\")),"]], basis: "contentshift", note: "" },
  { row: 129, from: "apps/web/src/workspace-administration.ts:171-175", to: "apps/web/src/workspace-administration.ts:442-446", file: WA, checks: [[442, "const fiscalYearStartMonth = integer("], [446, "if (fiscalYearStartMonth < 1 || fiscalYe"]], basis: "contentshift", note: "" },
  { row: 129, from: "apps/web/src/workspace-view.ts:6396", to: "apps/web/src/workspace-view.ts:6875", file: VG, checks: [[6875, "<p class=\"cp-activity-detail-note\">${escapeHtm"]], basis: "contentshift", note: "" },
  { row: 132, from: "apps/web/src/workspace-activity-details.ts:892", to: "apps/web/src/workspace-activity-details.ts:913", file: AD, checks: [[913, "item(\"activity_type\", \"type\")"]], basis: "read", note: "Activity Details renders the type as this General-tab field; 895 is the selected-row lookup" },
  { row: 132, from: "apps/web/src/workspace-view.ts:3495", to: "apps/web/src/workspace-view.ts:3804", file: VG, checks: [[3804, "getActivityCreateFieldLabel(state.locale, \"activity_type\")"]], basis: "read", note: "the New Activity form renders activity_type on this label/select line; 3562 is the data-date stamp" },
  { row: 132, from: "src/construction_pm/application/project_lifecycle.py:121-130", to: "src/construction_pm/application/project_lifecycle.py:137-146", file: PLC, checks: [[137, "DEFAULT_ACTIVITY_TYPES = frozenset("], [144, "\"WBS Summary\","]], basis: "read", note: "the six stored type strings are this frozenset; 123-130 is DATE_SYSTEMS and the MAX_* constants" },
  { row: 133, from: "apps/web/src/workspace-activity-details.ts:900-934,1267-1273", to: "apps/web/src/workspace-activity-details.ts:903-937,1270-1276", file: AD, checks: [[903, "const item = (...keys: string[])"], [936, "Constraints have not been read"], [1275, "remaining_units"], [1276, "percent_complete"]], basis: "read", note: "both spans slid by three lines; the ends re-anchored on their own content" },
  { row: 134, from: "apps/web/src/workspace-activity-details.ts:92-108,888-900", to: "apps/web/src/workspace-activity-details.ts:92-108,913-922", file: AD, checks: [[92, "{ id: \"general\""], [913, "\"Activity Type\""], [914, "\"Duration Type\""], [922, "\"Description\""]], basis: "read", note: "the general-tab fields this clause enumerates" },
  { row: 135, from: "apps/web/src/workspace-view.ts:1112-1116", to: "apps/web/src/workspace-view.ts:1129-1133", file: VG, checks: [[1129, "activityType: selected(\"activity_type\", \"Task"], [1133, "durationType: selected(\"duration_type\","]], basis: "contentshift", note: "" },
  { row: 137, from: "apps/web/src/main.ts:4118-4200", to: "apps/web/src/main.ts:6543-6636", file: MN, checks: [[6543, "form.className = \"cp-p6-inline-activity-editor\""], [6615, "costAccountSelect.name = \"cost_account_id\""], [6636, "form.append(costAccountLabel);"]], basis: "read", note: "the inline editor's own field block: name, duration, unit, WBS, duration type, cost account" },
  { row: 137, from: "apps/web/src/workspace-activity-details.ts:892", to: "apps/web/src/workspace-activity-details.ts:913", file: AD, checks: [[913, "item(\"activity_type\", \"type\")"]], basis: "read", note: "General displays the type on this line; 895 holds no field" },
  { row: 137, from: "apps/web/src/workspace-view.ts:3495", to: "apps/web/src/workspace-view.ts:144-156", file: VG, checks: [[144, "const ACTIVITY_CREATE_FIELDS = {"], [145, "activity_type: {"], [154, "\"WBS Summary\","]], basis: "read", note: "the six values the form offers are this option list; the clause names ACTIVITY_CREATE_FIELDS, not the render line" },
  { row: 138, from: "src/construction_pm/application/project_lifecycle.py:132-142", to: "src/construction_pm/application/project_lifecycle.py:148-158", file: PLC, checks: [[148, "# P6 Activity.DurationType values (V26 Help: \""], [158, "MAX_ACTIVITY_ID_AFFIX = 20"]], basis: "contentshift", note: "" },
  { row: 139, from: "apps/web/src/main.ts:4118-4200", to: "apps/web/src/main.ts:6543-6636", file: MN, checks: [[6543, "form.className = \"cp-p6-inline-activity-editor\""], [6615, "costAccountSelect.name = \"cost_account_id\""], [6636, "form.append(costAccountLabel);"]], basis: "read", note: "the inline editor field block the clause says omits percent_complete_type" },
  { row: 139, from: "apps/web/src/workspace-activity-details.ts:895", to: "apps/web/src/workspace-activity-details.ts:916", file: AD, checks: [[916, "item(\"percent_complete_type\""]], basis: "read", note: "General displays the type on this field line; 895 is the selected-row lookup" },
  { row: 139, from: "apps/web/src/workspace-view.ts:3498", to: "apps/web/src/workspace-view.ts:3807", file: VG, checks: [[3807, "getActivityCreateFieldLabel(state.locale, \"percent_complete_type\")"]], basis: "read", note: "the creation form selects percent_complete_type on this line; :3498 is a print-mark comment" },
  { row: 139, from: "src/construction_pm/application/project_lifecycle.py:131", to: "src/construction_pm/application/project_lifecycle.py:147", file: PLC, checks: [[147, "DEFAULT_PERCENT_COMPLETE_TYPES = frozenset({\"DURATION\", \"UNITS\", \"PHYSICAL\", \"SCOPE\"})"]], basis: "read", note: "the four values the clause enumerates are this frozenset; :131 is MAX_PROJECT_CALENDAR_ID" },
  { row: 140, from: "apps/web/src/workspace-activity-details.ts:913-919", to: "apps/web/src/workspace-activity-details.ts:916-922", file: AD, checks: [[916, "${field(locale, t(locale, \"% Complete Type\", \""], [922, "${field(locale, t(locale, \"Description\","]], basis: "contentshift", note: "" },
  { row: 141, from: "apps/web/src/workspace-activity-details.ts:904-934", to: "apps/web/src/workspace-activity-details.ts:907-937", file: AD, checks: [[907, "const gantt = activity?.gantt;"], [937, ");"]], basis: "contentshift", note: "" },
  { row: 142, from: "apps/web/src/workspace-activity-details.ts:932", to: "apps/web/src/workspace-activity-details.ts:953", file: AD, checks: [[953, "Physical % Complete"]], basis: "read", note: "the Status tab field" },
  { row: 143, from: "apps/web/src/main.ts:2043,2616", to: "apps/web/src/main.ts:2752,3523", file: MN, checks: [[2752, "P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES"], [3523, "P6_ACTIVITY_DELETE_CONFIRMATION_REQUIRED"]], basis: "read", note: "the two refusal codes the clause describes" },
  { row: 143, from: "apps/web/src/workspace-desktop-shell.ts:1398", to: "apps/web/src/workspace-desktop-shell.ts:2081", file: SH, checks: [[2081, "{ id: \"shortcut.delete\", label: { en: \"Delete"]], basis: "contentshift", note: "" },
  { row: 144, from: ":1315", to: ":1366", file: PC, checks: [[1366, "dissolve_routes,"]], basis: "read", note: "same token in the same file on the second row that quotes the mount" },
  { row: 144, from: "apps/web/src/workspace-desktop-shell.ts:698", to: "apps/web/src/workspace-desktop-shell.ts:769", file: SH, checks: [[769, "dissolve: { en:"]], basis: "read", note: "the refusal string" },
  { row: 144, from: "src/construction_pm/http/production_composition.py:1263", to: "src/construction_pm/http/production_composition.py:1307", file: PC, checks: [[1307, "dissolve_routes = build_dissolve_routes("]], basis: "contentshift", note: "" },
  { row: 144, from: "src/construction_pm/http/wsgi.py:163-171", to: "src/construction_pm/http/wsgi.py:172-180", file: WS, checks: [[172, "for routes in self._extra_routes:"], [180, "return response"]], basis: "contentshift-rigid", note: "" },
  { row: 144, from: "the command row at :288", to: "the command row at :295", file: TR, checks: [[295, "cmd(\"edit.dissolve\""]], basis: "read", note: "" },
  { row: 144, from: "the toolbar title at :1711", to: "the toolbar title at :1819", file: SH, checks: [[1819, "id: \"toolbar.dissolve\""]], basis: "read", note: "" },
  { row: 146, from: "apps/web/src/workspace-view.test.ts:2726", to: "apps/web/src/workspace-view.test.ts:3034", file: VGT, checks: [[3034, "for (const command of [\"edit.fill-down\", \"edit"]], basis: "contentshift", note: "" },
  { row: 146, from: "apps/web/src/workspace-view.ts:5124,2253", to: "apps/web/src/workspace-view.ts:5454,2303", file: VG, checks: [[5454, "renumber: { en:"], [2303, "\"edit.renumber\""]], basis: "read", note: "the reason string and the disabled context item" },
  { row: 147, from: "apps/web/src/main.ts:6129,6158", to: "apps/web/src/main.ts:6693,6722", file: MN, checks: [[6693, "addDateInput(\"suspend_date\""], [6722, "suspend_date: suspendInput.value"]], basis: "read", note: "the input and the payload field" },
  { row: 147, from: "apps/web/src/workspace-activity-details.ts:841-888,953-958,2355-2383", to: "apps/web/src/workspace-activity-details.ts:844-891,956-961,2358-2386", file: AD, checks: [[844, "function suspendResumeMarkup("], [956, "suspendResumeMarkup("], [2358, "kind === \"suspend-resume\""]], basis: "read", note: "all three spans slid by three lines and the signatures held" },
  { row: 147, from: "src/construction_pm/backend_p0/workspace_read_provider.py:559-560", to: "src/construction_pm/backend_p0/workspace_read_provider.py:596-597", file: WRP, checks: [[596, "(\"activity.suspend_date\", _optional_iso(activi"], [597, "(\"activity.resume_date\", _optional_iso(a"]], basis: "contentshift", note: "" },
  { row: 147, from: "src/construction_pm/p6_activity_master_api.py:81-82", to: "src/construction_pm/p6_activity_master_api.py:84-85", file: "src/construction_pm/p6_activity_master_api.py", checks: [[84, "\"suspend_date\": _optional_iso(item.suspend_dat"], [85, "\"resume_date\": _optional_iso(item.resume"]], basis: "contentshift", note: "" },
];


// DISCLOSES - coordinates the census called drifted that were measured and left alone, because the content the row
// cites still sits on the cited lines. Leaving a number untouched is a claim too, so each entry carries the boundary
// lines it was checked against and is re-measured here on every run.
const DISCLOSES = [
  { row: 4, token: "apps/web/src/workspace-administration.ts:28-37", file: WA, checks: [[28, "\"issue_type\","], [37, "export type AdminDictionaryCode = (typeof ADMI"]], why: "authored span still contiguous at the cited lines (run=9/9); clause identifiers on the cited span:" },
  { row: 11, token: "apps/web/src/workspace-formats.ts:182", file: WF, checks: [[182, "export function formatDurationQuantity("]], why: "authored span still contiguous at the cited lines (run=1/1); clause identifiers on the cited span: formatDurationQuantity" },
  { row: 23, token: "src/construction_pm/p6_financial_period_repository.py:135-239", file: "src/construction_pm/p6_financial_period_repository.py", checks: [[135, "),"], [239, "single transaction. A period that clashes with"]], why: "authored span still contiguous at the cited lines (run=89/89); clause identifiers on the cited span: create_batch, P6FinancialPeriodBatch" },
  { row: 49, token: "global_change_definition.py:83-92", file: "src/construction_pm/global_change_definition.py", checks: [[83, "* **Operators and functions outside the frozen"], [92, "can keep. A literal blank *is* expressible tod"]], why: "authored span still contiguous at the cited lines (run=10/10); clause identifiers on the cited span:" },
  { row: 49, token: "workspace-global-changes.ts:686", file: "apps/web/src/workspace-global-changes.ts", checks: [[686, "if (gaps.functions.length) items.push(`${say(\""]], why: "authored span still contiguous at the cited lines (run=1/1); clause identifiers on the cited span:" },
  { row: 53, token: "global_change_definition.py:83-92", file: "src/construction_pm/global_change_definition.py", checks: [[83, "* **Operators and functions outside the frozen"], [92, "can keep. A literal blank *is* expressible tod"]], why: "authored span still contiguous at the cited lines (run=10/10); clause identifiers on the cited span: DayOfWeek" },
  { row: 53, token: "workspace-global-changes.ts:686", file: "apps/web/src/workspace-global-changes.ts", checks: [[686, "if (gaps.functions.length) items.push(`${say(\""]], why: "authored span still contiguous at the cited lines (run=1/1); clause identifiers on the cited span:" },
  { row: 60, token: "apps/web/src/resource-usage.ts:173-291", file: "apps/web/src/resource-usage.ts", checks: [[173, "export function buildResourceUsage("], [291, "export function groupResourceUsageBuckets("]], why: "authored span still contiguous at the cited lines (run=114/114); no code identifier in the clause - the census's complaint rests on the phrase server-side" },
  { row: 61, token: "apps/web/src/resource-usage.ts:173-291", file: "apps/web/src/resource-usage.ts", checks: [[173, "export function buildResourceUsage("], [291, "export function groupResourceUsageBuckets("]], why: "authored span still contiguous at the cited lines (run=114/114); no code identifier in the clause - the census's complaint rests on the phrase bucket-editing" },
  { row: 65, token: "apps/web/src/resource-usage.ts:173-291", file: "apps/web/src/resource-usage.ts", checks: [[173, "export function buildResourceUsage("], [291, "export function groupResourceUsageBuckets("]], why: "authored span still contiguous at the cited lines (run=114/114); no code identifier in the clause - the census's complaint rests on the phrase per-bucket" },
  { row: 69, token: "apps/web/src/workspace-activity-steps.ts:84", file: "apps/web/src/workspace-activity-steps.ts", checks: [[84, "export async function loadActivitySteps("]], why: "authored span still contiguous at the cited lines (run=1/1); no code identifier in the clause - the census's complaint rests on the phrase step-template" },
  { row: 87, token: "apps/web/src/workspace-wbs-display.ts:303", file: "apps/web/src/workspace-wbs-display.ts", checks: [[303, "* activity, so a group level never invents an"]], why: "authored span still contiguous at the cited lines (run=1/1); no code identifier in the clause - the census's complaint rests on the phrase shell.t, workspace-desktop-shell.t" },
  { row: 111, token: "src/construction_pm/wbs_master_repository.py:29-35", file: "src/construction_pm/wbs_master_repository.py", checks: [[29, "class WBSStatus(str, Enum):"], [35, "WHAT_IF = \"what_if\""]], why: "authored span still contiguous at the cited lines (run=6/6); no code identifier in the clause - the census's complaint rests on the phrase percent-complete" },
  { row: 140, token: "apps/web/src/workspace-progress.ts:232-257", file: "apps/web/src/workspace-progress.ts", checks: [[232, "const remainingRaw = input.remainingDuration.t"], [257, "remaining_duration: remaining,"]], why: "authored span still contiguous at the cited lines (run=26/26); no code identifier in the clause - the census's complaint rests on the phrase at-complete" },
  { row: 147, token: "src/construction_pm/scheduling/activity_suspend_resume.py:36-113", file: "src/construction_pm/scheduling/activity_suspend_resume.py", checks: [[36, "RESUME_DATE_WITHOUT_SUSPEND_DATE = \"RESUME_DAT"], [113, "return None"]], why: "authored span still contiguous at the cited lines (run=65/65); clause identifiers on the cited span: suspend_resume_violation" },
  { row: 147, token: "apps/web/src/workspace-presentation.ts:56", file: PR, checks: [[56, "/** Bar Settings > \"Calendar nonwork time\": ne"]], why: "authored span still contiguous at the cited lines (run=1/1); no code identifier in the clause - the census's complaint rests on the phrase activity-type, unit-tested" },
  { row: 148, token: "apps/web/src/resource-explorer.ts:718", file: "apps/web/src/resource-explorer.ts", checks: [[718, "return `<div class=\"cp-explorer-bar\"><span cla"]], why: "authored span still contiguous at the cited lines (run=1/1); clause identifiers on the cited span:" },
  { row: 150, token: "apps/web/src/resource-explorer.ts:701-705", file: "apps/web/src/resource-explorer.ts", checks: [[701, "// The By Role view is already keyed by role,"], [705, "query.view === \"role\" ? EXPLORER_GROUPS.filter"]], why: "authored span still contiguous at the cited lines (run=5/5); clause identifiers on the cited span:" },
  { row: 28, token: ":197", file: OBS, checks: [[197, "def upsert(self, node: P6OBSNode) -> P6OBSNode:"]], why: "read: 119 is the SQLite upsert and 197 the Postgres upsert, both still on their cited lines, exactly as the clause says" },
  { row: 10, token: "authoritative_schedule_input_composer.py:208", file: "src/construction_pm/authoritative_schedule_input_composer.py", checks: [[208, "def _hours_per_day_for_rate("]], why: "the clause's subject is the hours-per-day resolution this def implements; TimePeriods and resolve_hours_per_day are named by the other cite in the same sentence" },
  { row: 104, token: "workspace-administration.ts:848-856", file: WA, checks: [[849, "return { ok: true, data: parseExceptionSiteList(result.data) };"], [856, "Ask the server which of these urls a user may launch"]], why: "HISTORICAL MENTION - the row quotes this number as an old anchor that no longer describes the preferences panel, so renumbering it would invert the sentence's claim; re-measured today the span holds the exception-site list (849) and the launch-url docstring (856), which is the mismatch the sentence records" },
  { row: 104, token: "workspace-desktop-shell.ts:1062-1082", file: SH, checks: [[1063, "if (!windowSwitcher.includes(key)) windowSwitcher.push(key);"], [1082, "id: `file.recent.${project.id}`,"]], why: "HISTORICAL MENTION - quoted as an old anchor that no longer describes the Admin menu; re-measured today the span builds the window switcher (1063) and recent-project ids (1082) rather than the menu, so the number stays as its author wrote it" },
];


// A table entry is really three things: the coordinate the register spells today ("from"), the claim it supports
// (the anchor TEXTS), and a cached pair of numbers ("to"). A merge that inserts lines above those numbers makes the
// cache stale while the claim stays true - main's TOOLS-005 delivery shifted 133 of the 152 landed anchors this way,
// inside one merge. Refusing to write is safe but useless, and hand-retyping numbers is what produced the drift in
// the first place. So the numbers are re-derived from the anchors here, and an entry whose anchors cannot place it
// unambiguously is reported as needing a read instead of being guessed.
const SLIDE_TOL = 400;
const SPAN_GROW_LIMIT = 220;
// Both scans below are repeated per decision AND per planted control, so they are memoised: an un-memoised
// occurrence scan made a 152-entry table cost minutes, which is how a checker stops being run before a merge.
const occCache = new Map();
const normCache = new Map();
function trimCached(rel, i) {
  const k = rel + "\u0000" + i;
  if (!normCache.has(k)) normCache.set(k, trim((bodyOf(rel) || [])[i - 1]));
  return normCache.get(k);
}
const rowNormCache = new Map();
function rowNorm(i) {
  if (!rowNormCache.has(i)) rowNormCache.set(i, norm(lines[i - 1] || ""));
  return rowNormCache.get(i);
}
function occurrences(rel, want) {
  const k = rel + "\u0000" + want;
  if (occCache.has(k)) return occCache.get(k);
  const B = bodyOf(rel) || [];
  const out = [];
  for (let i = 0; i < B.length; i++) if (trim(B[i]).includes(want)) out.push(i + 1);
  occCache.set(k, out);
  return out;
}
function tokenTail(tok) { const i = (tok || "").lastIndexOf(":"); return i < 0 ? null : { head: tok.slice(0, i + 1), tail: tok.slice(i + 1) }; }
// Shifts every number in the coordinate part of a token, leaving the prose tail alone: ":1450-1496" -> ":1700-1746",
// ":4903 the [data-admin-currency-row]" -> ":5152 the [data-admin-currency-row]".
function shiftToken(tok, shift) {
  const t = tokenTail(tok);
  if (!t || !/\d/.test(t.tail)) return null;
  let touched = 0;
  const next = t.tail.replace(/\d+/g, (m) => { touched++; return String(Number(m) + shift); });
  return touched ? t.head + next : null;
}
function spansOf(tail) {
  return (tail.match(/\d+(?:\s*[-\u2013]\s*\d+)?/g) || []).map((n) => n.split(/\s*[-\u2013]\s*/).map(Number));
}
// Rewrites only the first coordinate run (the span the anchors belong to) so a comma-list tail keeps its own numbers;
// a token whose tail carries several runs is refused, because guessing which run the anchors place would be invention.
function rebuildToken(tok, a, b) {
  const t = tokenTail(tok);
  if (!t) return null;
  const runs = spansOf(t.tail);
  if (runs.length !== 1) return null;
  const single = runs[0].length === 1;
  const first = t.tail.match(/\d+(?:\s*[-\u2013]\s*\d+)?/);
  if (!first) return null;
  const rep = single ? String(a) : a + "-" + b;
  return t.head + t.tail.slice(0, first.index) + rep + t.tail.slice(first.index + first[0].length);
}
// Rebuilds a tail in which every run was placed by its own anchor. Substitution follows the order the numbers appear,
// so a comma list keeps its separators and its prose tail byte for byte.
function rebuildRuns(tok, placedRuns) {
  const t = tokenTail(tok);
  if (!t) return null;
  let i = 0;
  const next = t.tail.replace(/\d+(?:\s*[-\u2013]\s*\d+)?/g, (m) => {
    const r = placedRuns[i++];
    if (!r) return m;
    return r.length > 1 ? r[0] + "-" + r[1] : String(r[0]);
  });
  return i === placedRuns.length ? t.head + next : null;
}
function slideEntry(d, B, tokenIn) {
  const checks = d.checks || [];
  if (!B) return { ok: false, why: "cited file unreadable" };
  if (!checks.length) return { ok: false, why: "entry carries no anchor text to slide from" };
  const cand = checks.map(([ln, want]) => ({ ln, want, occ: occurrences(d.file, want) }));
  for (const c of cand) if (!c.occ.length) return { ok: false, why: "anchor text absent from the file: [" + c.want.slice(0, 40) + "]" };
  // A comma-list token ("…py:56,484") cites several blocks in one coordinate, so one shared shift cannot place it: each
  // of its numbers belongs to the anchor written beside it. Pairing them is sound only when the counts match, every
  // anchor is unique, and the occurrences keep the order the numbers are written in; anything less is a guess.
  const mt = tokenTail(tokenIn || d.to);
  const mruns = mt ? spansOf(mt.tail) : [];
  if (mruns.length > 1) {
    if (mruns.length !== cand.length) return { ok: false, why: "token carries " + mruns.length + " coordinate runs but the entry cites " + cand.length + " anchors, so the pairing would be a guess" };
    if (cand.some((c) => c.occ.length !== 1)) return { ok: false, why: "a comma-list coordinate has a repeated anchor, so the pairing would be a guess" };
    const occ = cand.map((c) => c.occ[0]);
    for (let i = 1; i < occ.length; i++) if (occ[i] <= occ[i - 1]) return { ok: false, why: "the anchors of a comma-list coordinate are out of order in the file, so the pairing would be a guess" };
    const moved = mruns.map((r, i) => { const s = occ[i] - cand[i].ln; return { a: r[0] + s, b: r.length > 1 ? r[1] + s : undefined, shift: s }; });
    if (moved.some((r) => Math.abs(r.shift) > SLIDE_TOL || r.a < 1)) return { ok: false, why: "a comma-list anchor sits more than " + SLIDE_TOL + " lines from its recorded place" };
    if (moved.some((r) => r.b !== undefined && (r.b < r.a || r.b > B.length))) return { ok: false, why: "a comma-list span no longer fits inside the cited file" };
    const nextRuns = rebuildRuns(tokenIn || d.to, moved.map((r) => (r.b === undefined ? [r.a] : [r.a, r.b])));
    if (!nextRuns) return { ok: false, why: "coordinate token could not be renumbered" };
    return { ok: true, shift: moved[0].shift, to: nextRuns, checks: cand.map((c, i) => [occ[i], c.want]), grew: false };
  }
  const unique = cand.filter((c) => c.occ.length === 1);
  if (!unique.length) return { ok: false, why: "no anchor text is unique in the file, so the offset would be a guess" };
  const support = new Map();
  for (const c of unique) for (const o of c.occ) {
    const s = o - c.ln;
    if (Math.abs(s) > SLIDE_TOL) continue;
    support.set(s, (support.get(s) || 0) + 1);
  }
  const ranked = [...support.entries()].sort((x, y) => y[1] - x[1] || Math.abs(x[0]) - Math.abs(y[0]));
  if (!ranked.length) return { ok: false, why: "every unique anchor sits more than " + SLIDE_TOL + " lines from its recorded place" };
  if (ranked.length > 1 && ranked[0][1] === ranked[1][1]) return { ok: false, why: "anchors disagree about the offset (" + ranked.slice(0, 3).map((e) => e.join(":")).join(" ") + ")" };
  const shift = ranked[0][0];
  const placed = [];
  for (const c of cand) {
    const near = c.occ.map((o) => ({ o, dist: Math.abs(o - (c.ln + shift)) })).sort((x, y) => x.dist - y.dist)[0];
    if (!near || near.dist > SPAN_GROW_LIMIT) return { ok: false, why: "anchor [" + c.want.slice(0, 40) + "] has no occurrence near line " + (c.ln + shift) };
    placed.push({ ln: near.o, want: c.want, moved: near.o !== c.ln + shift });
  }
  const tok = tokenIn || d.to;
  const t = tokenTail(tok);
  if (!t) return { ok: false, why: "coordinate token has no colon to renumber" };
  const runs = spansOf(t.tail);
  if (runs.length !== 1) return { ok: false, why: "token carries " + runs.length + " coordinate runs; the slide places only the first" };
  let a = runs[0][0] + shift, b = runs[0].length > 1 ? runs[0][1] + shift : a;
  const lo = Math.min(...placed.map((p) => p.ln)), hi = Math.max(...placed.map((p) => p.ln));
  if (lo < a || hi > b) {
    const na = Math.min(a, lo), nb = Math.max(b, hi);
    if (nb - b > SPAN_GROW_LIMIT || a - na > SPAN_GROW_LIMIT) return { ok: false, why: "anchors span outside the cited block by more than " + SPAN_GROW_LIMIT + " lines" };
    a = na; b = nb;
  }
  const next = rebuildToken(tok, a, b);
  if (!next) return { ok: false, why: "coordinate token could not be renumbered" };
  return { ok: true, shift, to: next, checks: placed.map((p) => [p.ln, p.want]), grew: hi > (runs[0][1] || runs[0][0]) + shift || lo < runs[0][0] + shift };
}
// Rows are the one thing a repair round cannot cache: a merge that adds a register row shifts every row number below
// it. Two keys survive that. The first is the row's Help address - chapter, section, title - read from the register as
// it stood at BASE_REV, the commit this decision table was authored against; the second is the coordinate the decision
// rewrites, which only identifies a row when exactly one row spells it. The address is tried first because it is the
// row's own identity, while a coordinate can be reworded by the very merge that moved it.
const BASE_REV = "a361b145c";
const triple = (l) => { const f = (l || "").replace(/\r$/, "").split("\t"); return f.length < 3 ? "" : [f[0], f[1], f[2]].join("||"); };
const rowHits = (row, d) => { const own = d.to || d.token || ""; return hitsOf(cell(row), d.from || "").length > 0 || (own ? hitsOf(cell(row), own).length > 0 : false); };
const addrStats = { base: "unread", oldRows: 0, unmoved: 0, shifted: 0, lost: 0, dup: 0 };
let addrByOld = null;
function addresses() {
  if (addrByOld) return addrByOld;
  let blob = null;
  try { blob = execFileSync("git", ["-C", repo, "show", BASE_REV + ":" + REG], { encoding: "latin1", maxBuffer: 1 << 28 }).split(/\r?\n/); }
  catch { blob = null; }
  const m = new Map();
  if (!blob) { addrStats.base = "unavailable"; addrByOld = m; return m; }
  // Rows are addressed by file line number here, so cell(row) = lines[row - 1] and row 1 is the header. Every index
  // below is converted once, at the boundary, rather than mixing a 0-based scan with a 1-based row.
  const seen = new Map();
  blob.forEach((l, i) => { const t = triple(l); if (!t || i === 0) return; if (seen.has(t)) { seen.set(t, 0); addrStats.dup++; return; } seen.set(t, i + 1); addrStats.oldRows++; });
  const uniq = new Map();
  const first = new Map();
  lines.forEach((l, i) => { const t = triple(l); if (!t || i === 0) return; uniq.set(t, (uniq.get(t) || 0) + 1); if (!first.has(t)) first.set(t, i + 1); });
  seen.forEach((oldRow, t) => {
    if (!oldRow) { addrStats.dup--; addrStats.lost++; return; }
    if (uniq.get(t) !== 1) { addrStats.lost++; return; }
    const newRow = first.get(t);
    m.set(oldRow, newRow);
    if (newRow === oldRow) addrStats.unmoved++; else addrStats.shifted++;
  });
  addrStats.base = "mapped";
  addrByOld = m;
  return m;
}
function resolveRow(d) {
  // An empty needle makes hitsOf report a match at every offset, so a disclosure entry (which carries "token", never
  // "to") used to look "already landed" only after quadratic backtracking through the cell.
  const own = d.to || d.token || "";
  if (!own) return { row: d.row, rekeyed: false, ambiguous: -1 };
  const addr = addresses().get(Number(d.row));
  // Diagnostic only: which row the resolver chose and why. The resolver has four exits and a wrong one silently sends
  // a rewrite to a row that never carried the coordinate, so the choice has to be readable per token.
  const tr = process.env.CB45_ROWS;
  let carrierRows = null;
  const carriersOf = () => {
    if (carrierRows) return carrierRows;
    const w = norm(d.from);
    carrierRows = [];
    if (w) for (let i = 1; i < lines.length; i++) if (rowNorm(i).includes(w)) carrierRows.push(i);
    return carrierRows;
  };
  const trace = (row, method) => {
    if (!tr || !String(d.from || "").includes(tr)) return { row, rekeyed: row !== Number(d.row), method };
    console.log("ROWSET authored=" + d.row + " addr=" + (addr || "none") +
      " carriers=" + JSON.stringify(tr ? carriersOf() : []) +
      " addrHasFrom=" + (addr ? (hitsOf(cell(addr), d.from).length ? "y" : "n") : "-") +
      " addrHasTo=" + (addr ? (hitsOf(cell(addr), own).length ? "y" : "n") : "-") +
      " -> " + row + " via " + method);
    return { row, rekeyed: row !== Number(d.row), method };
  };
  // The Help address triple is authoritative whenever it resolves. Content is a tiebreaker only for rows the base
  // revision cannot name. This ordering matters: resolveRow runs BEFORE the anchor slide, so a landed decision's row
  // carries neither the authored "from" nor the authored "to" but the SLID target - and a content-first resolver then
  // walked off to whichever other row still spelled the drifted coordinate, silently aiming a topic's repair at a
  // different topic's evidence cell. Row 106 ("Admin Menu") and row 13 ("Setting the Industry Type") both spelled
  // ":288 AdministrationPreferences"; the address keeps the decision on the row its author wrote.
  if (addr) return trace(addr, rowHits(addr, d) ? "address" : "address-position");
  if (rowHits(Number(d.row), d)) return trace(Number(d.row), "authored");
  if (!norm(d.from)) return { row: d.row, rekeyed: false, ambiguous: -1 };
  const carriers = carriersOf();
  if (carriers.length === 1) return trace(carriers[0], "token");
  return { row: d.row, rekeyed: false, ambiguous: carriers.length };
}
const slideStats = { slid: 0, refused: 0, rekeyed: 0, grew: 0, rekeyAddr: 0, rekeyToken: 0, reasons: [] };
function settle(d, kind) {
  const trace = process.env.CB45_TRACE;
  const _t = trace ? Date.now() : 0;
  const out = settleOnce(d, kind);
  if (trace) console.error("SETTLE " + kind + " R" + d.row + " ms=" + (Date.now() - _t) + " " + String(d.from || d.token || "").slice(0, 40));
  return out;
}
function settleOnce(d, kind) {
  const rk = resolveRow(d);
  const base = { ...d, row: rk.row };
  if (rk.rekeyed) { slideStats.rekeyed++; if (String(rk.method || "").startsWith("address")) slideStats.rekeyAddr++; else slideStats.rekeyToken++; }
  const B = d.file ? bodyOf(d.file) : null;
  const token = kind === "decision" ? d.to : d.token;
  const t = tokenTail(token);
  const verify = (checks) => (checks || []).every(([ln, want]) => { const x = B ? trimCached(d.file, ln) : ""; return x && x.includes(want); });
  if (verify(base.checks) && !(t && spansOf(t.tail).some((r) => r.some((n) => B && n > B.length)))) return base;
  const s = slideEntry(base, B, token);
  if (!s.ok) { slideStats.refused++; slideStats.reasons.push(kind + " R" + base.row + " [" + token + "]: " + s.why); return base; }
  slideStats.slid++;
  if (s.grew) slideStats.grew++;
  return kind === "decision" ? { ...base, to: s.to, checks: s.checks, slid: s.shift } : { ...base, token: s.to, checks: s.checks, slid: s.shift };
}
const SETTLED = DECISIONS.map((d) => settle(d, "decision"));
const SETTLED_DISCLOSES = DISCLOSES.map((d) => settle(d, "disclose"));

function numberGuard(list, kind, red) {

  let checked = 0;
  for (const d of list) {
    const token = kind === "decision" ? d.to : d.token;
    const tail = token.slice(token.lastIndexOf(":") + 1);
    const head = /^\d+(?:\s*[-\u2013]\s*\d+)?((?:\s*,\s*\d+(?:\s*[-\u2013]\s*\d+)?)*)(.*)$/.exec(tail);
    if (!head) { red.push("unparsable-coordinate R" + d.row + " [" + token + "]"); continue; }
    if (/[0-9]/.test(head[2])) red.push("prose-digits R" + d.row + " [" + token + "]");
    const B = d.file ? bodyOf(d.file) : null;
    for (const n of tail.slice(0, tail.length - head[2].length).match(/\d+(?:\s*[-\u2013]\s*\d+)?/g) || []) {
      const parts = n.split(/\s*[-\u2013]\s*/);
      const a = Number(parts[0]);
      const b = parts.length > 1 ? Number(parts[1]) : a;
      checked++;
      if (b < a) red.push("backwards R" + d.row + " " + token);
      if (d.file && B && (b > B.length || a < 1)) red.push("beyond-eof R" + d.row + " " + d.file + ":" + b);
    }
  }
  return checked;
}

function evaluateDisclosures(list) {
  const red = [];
  let checked = 0;
  for (const d of list) {
    const c = cell(d.row);
    if (!hitsOf(c, d.token).length) { red.push("disclosed-token-absent R" + d.row + " [" + d.token + "]"); continue; }
    const B = d.file ? bodyOf(d.file) : null;
    if (d.file && !B) { red.push("unreadable " + d.file); continue; }
    for (const [ln, want] of (d.checks || [])) {
      checked++;
      const t = B ? trim(B[ln - 1]) : "";
      if (!t || !t.includes(want)) red.push("disclose-anchor R" + d.row + " " + (d.file || "") + ":" + ln + " want [" + want + "] got [" + t.slice(0, 60) + "]");
    }
  }
  // numberGuard reports how many numbers it validated and pushes its own findings into the same red array; the
  // count must be added to the check total, not concatenated onto the failure list (which once printed "RED 51").
  const guarded = numberGuard(list, "disclose", red);
  return { red, checked: checked + guarded };
}

function evaluate(list) {
  const red = [];
  let replaced = 0, checked = 0, applied = 0;
  const perRow = new Map();
  for (const d of list) {
    if (norm(d.from) === norm(d.to)) { red.push("noop R" + d.row + " " + d.from); continue; }
    const c = cell(d.row);
    const hits = hitsOf(c, d.from);
    // After --apply the register carries the NEW coordinate and the old one is gone from the cell, so a checker that
    // only looks for "from" can never re-verify its own work: it would report every landed repair as absent. The
    // rewrite is therefore judged on the state it produced - the target token must be present and its boundary lines
    // must still hold the content - while a token that matches neither is the genuine defect.
    const done = !hits.length && hitsOf(c, d.to).length;
    if (!hits.length && !done) { red.push("absent R" + d.row + " [" + d.from + "]"); continue; }
    // An applied repair must read as applied. A decision whose OLD token still sits in the cell after --apply is a
    // rewrite that did not land (or that a same-row sibling overwrote), so --apply would not be a no-op. Named only
    // under the flag because the aggregate count is what the gate prints.
    if (process.env.CB45_PENDING && hits.length) console.log("PENDING R" + d.row + " [" + d.from + "] -> [" + d.to + "] hits=" + hits.length + " to_present=" + (hitsOf(c, d.to).length ? "yes" : "no"));
    // The historical-mention guard: locate the token in the sentence and refuse the rewrite if that sentence is the
    // one declaring the anchor stale. Checked for both spellings so a decision cannot dodge it by landing first.
    let staleClause = "";
    for (const [tok, off] of [[d.from, hits[0]], [d.to, (done ? hitsOf(c, d.to)[0] : -1)]]) {
      if (!tok || off === undefined || off < 0) continue;
      const sc = staleClauseOf(c, off);
      if (sc) { staleClause = sc; break; }
    }
    if (staleClause) { red.push("historical-mention R" + d.row + " [" + d.from + "] quoted as stale: " + staleClause); continue; }
    if (done) applied++;
    const B = d.file ? bodyOf(d.file) : null;
    if (d.file && !B) { red.push("unreadable " + d.file); continue; }
    for (const [ln, want] of (d.checks || [])) {
      checked++;
      const t = B ? trim(B[ln - 1]) : "";
      if (!t || !t.includes(want)) red.push("anchor R" + d.row + " " + (d.file || "") + ":" + ln + " want [" + want + "] got [" + t.slice(0, 60) + "]");
    }
    // Only the digits of the coordinate may be range-checked. A digit scan over the whole target reads the zero out
    // of a path like backend_p0 and reports a bogus beyond-eof, and it would silently swallow a number a later author
    // put into trailing prose, so prose digits are refused rather than ignored.
    checked += numberGuard([d], "decision", red);
    replaced += done ? 1 : hits.length;
    // Only a decision the cell still carries as the OLD coordinate has work to do. An already-landed one is verified
    // above and kept out of the apply map, so --apply is idempotent rather than throwing on "wrote nothing".
    if (done) continue;
    if (!perRow.has(d.row)) perRow.set(d.row, []);
    perRow.get(d.row).push(d);
  }
  // Two decisions that spell the same coordinate at different lengths (the census's bare ":797" and a hand note's
  // "currency_conversion at :797") both match once, and the shorter occurrence sits inside the longer one. Applied in
  // sequence the second then has nothing left to write, so the table is refused here - before any byte is written -
  // rather than crashing halfway through the rewrite. The test uses the same boundary rules as the rewrite itself:
  // "workspace-view.ts:5492-5522" nests inside "apps/web/src/workspace-view.ts:5492-5522" as text, but that occurrence
  // is not a hit the bare token could ever match, so the qualified and bare spellings are two coordinates, not one.
  for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
    const A = list[i], B = list[j];
    if (A.row !== B.row || A.from === B.from) continue;
    const nest = A.from.length < B.from.length ? hitsOf(B.from, A.from).length : A.from.length > B.from.length ? hitsOf(A.from, B.from).length : 0;
    if (nest) red.push("overlapping-tokens R" + A.row + " [" + A.from + "] nests inside [" + (A.from.length < B.from.length ? B.from : A.from) + "]");
  }
  return { red, replaced, checked, applied, perRow };
}

// The checker must be able to fail, so five falsifications are planted for the rewrite leg and two for the
// disclosure leg; each has to be caught.
{
  const first = DECISIONS[0];
  const plants = [
    { label: "coordinate-absent", probe: { row: first.row, from: "zz/planted-absent-file.ts:1", to: "zz/planted-absent-file.ts:9", file: first.file, checks: [] } },
    { label: "anchor-not-on-line", probe: { row: first.row, from: first.from, to: first.to, file: first.file, checks: [[4000, "ZZ PLANTED TEXT THAT IS NOT ON THIS LINE ZZ"]] } },
    { label: "noop-rewrite", probe: { row: first.row, from: first.from, to: first.from, file: first.file, checks: first.checks } },
    // The coordinate leg has to reject a number past the end of the file and a coordinate it cannot parse; a table
    // whose only guard is the anchor check would still pass a rewrite that points at nothing.
    { label: "beyond-eof", probe: { row: first.row, from: first.from, to: first.file + ":999999", file: first.file, checks: [] } },
    { label: "prose-digits", probe: { row: first.row, from: first.from, to: first.to + " on page 999999", file: first.file, checks: first.checks } },
  ];
  let caught = 0;
  for (const p of plants) {
    const r = evaluate([p.probe]);
    if (r.red.length) caught++;
    else console.log("PLANT NOT CAUGHT: " + p.label);
  }
  console.log("CONTROL planted_falsifications_caught=" + caught + "/" + plants.length);
  if (caught !== plants.length) throw new Error("the repair checker cannot detect its own planted errors");
  // The needle guard has to hold: an empty token must report no hit rather than "everywhere", because a caller that
  // treats hits as presence would rewrite a coordinate it never found.
  const emptyHit = hitsOf("apps/web/src/x.ts:12 and apps/web/src/x.ts:14", "");
  const emptyWrite = replaceHits("abc", "", "zz");
  console.log("CONTROL empty_needle=" + (emptyHit.length === 0 && emptyWrite === "abc" ? "ok" : "RED hits=" + emptyHit.length));
  if (emptyHit.length || emptyWrite !== "abc") throw new Error("an empty coordinate token is being treated as present");
  // A table that nests two spellings of one coordinate is the failure mode the apply loop used to discover halfway
  // through writing, so it has to be caught by the checker itself.
  const overlap = evaluate([first, { row: first.row, from: "note " + first.from, to: "note " + first.to, file: first.file, checks: [] }]);
  const overlapCaught = overlap.red.some((s) => s.startsWith("overlapping-tokens R" + first.row));
  console.log("CONTROL planted_overlap_refused=" + (overlapCaught ? "ok" : "RED"));
  if (!overlapCaught) throw new Error("the repair checker accepts two decisions that fight over one coordinate");
  // The disclosure leg must be able to fail too: a token that is no longer in the cell, and an anchor line that no
  // longer carries the text, are the two ways "we checked this one and left it" quietly becomes "we never looked".
  const dfirst = DISCLOSES[0];
  const dplants = [
    { label: "disclosed-token-absent", probe: { row: dfirst.row, token: "zz/planted-disclosed-token.ts:7", file: dfirst.file, checks: [] } },
    { label: "disclose-anchor-stale", probe: { row: dfirst.row, token: dfirst.token, file: dfirst.file, checks: [[4000, "ZZ PLANTED DISCLOSE ANCHOR ZZ"]] } },
  ];
  let dcaught = 0;
  for (const p of dplants) {
    const r = evaluateDisclosures([p.probe]);
    if (r.red.length) dcaught++;
    else console.log("PLANT NOT CAUGHT: " + p.label);
  }
  console.log("CONTROL planted_disclose_plants_caught=" + dcaught + "/" + dplants.length);
  if (dcaught !== dplants.length) throw new Error("the disclosure checker cannot detect its own planted errors");
  // The landed-decision branch must not become a free pass. A decision whose OLD token is gone and whose TARGET token
  // is present has to be accepted as already applied (so --check works after --apply, which is how a reviewer audits
  // the repair), while the same decision with a boundary line that no longer holds the content still has to be red.
  const landed = { row: dfirst.row, from: "zz/planted-landed-source.ts:1", to: dfirst.token, file: dfirst.file, checks: dfirst.checks };
  const landedRun = evaluate([landed]);
  const landedStale = evaluate([{ ...landed, checks: [[4000, "ZZ PLANTED LANDED ANCHOR ZZ"]] }]);
  const landedOk = landedRun.red.length === 0 && landedRun.applied === 1 && landedStale.red.length > 0;
  console.log("CONTROL landed_decision_verified=" + (landedOk ? "ok applied=" + landedRun.applied + " stale_red=" + landedStale.red.length : "RED") +
    " clean_red=" + landedRun.red.length);
  if (!landedOk) throw new Error("the repair checker cannot tell an applied decision from a broken one");
}

// A coordinate cannot be both moved and left alone. The row-27 case: a decision rewrote "enforced at :211" while a
// disclosure carried the bare ":211" as measured-unchanged, so --apply consumed the disclosure's token and the table
// only noticed afterwards, when the disclosure leg reported the token absent. Refusing the collision here means the
// instrument cannot ship a table that contradicts itself.
function crossRef(decisions, disclosures) {
  const red = [];
  for (const dc of disclosures) for (const dd of decisions) {
    if (Number(dc.row) !== Number(dd.row)) continue;
    const intoFrom = hitsOf(dd.from, dc.token).length || hitsOf(dc.token, dd.from).length;
    const intoTo = hitsOf(dd.to, dc.token).length || hitsOf(dc.token, dd.to).length;
    if (intoFrom || intoTo) {
      red.push("disclose-vs-rewrite R" + dc.row + " [" + dc.token + "] is also rewritten by [" + dd.from + "] -> [" + dd.to + "]");
    }
  }
  return red;
}
const collisions = crossRef(DECISIONS, DISCLOSES);
for (const s of collisions.slice(0, 10)) console.log("RED " + s);
if (collisions.length) { console.log("TOPIC-REPAIR RED collisions=" + collisions.length); process.exit(1); }
console.log("CONTROL disclose_vs_rewrite_guard=ok decisions=" + DECISIONS.length + " disclosures=" + DISCLOSES.length);
{
  // The guard has to be able to fail: the real row-27 pair, and a same-row pair on two different coordinates that
  // must NOT be flagged, or the rule is just "never allow two entries on one row".
  const probe = DISCLOSES[0], mate = DECISIONS.find((d) => Number(d.row) === Number(probe.row) && hitsOf(d.from, probe.token).length);
  const caught = mate ? crossRef([mate], [probe]).length === 1 : true;
  const stranger = DECISIONS.find((d) => Number(d.row) === Number(probe.row) && !hitsOf(d.from, probe.token).length && !hitsOf(probe.token, d.from).length && !hitsOf(d.to, probe.token).length);
  const clean = !stranger || crossRef([stranger], [probe]).length === 0;
  console.log("CONTROL planted_collision=" + (caught && clean ? "ok" : "RED") + " nested=" + (mate ? 1 : 0) + " distinct_row_pair=" + (stranger ? 1 : 0));
  if (!caught || !clean) throw new Error("the collision guard is not discriminating");
}

const run = evaluate(SETTLED);
const drun = evaluateDisclosures(SETTLED_DISCLOSES);
const allRed = run.red.concat(drun.red);
const byBasis = {};
for (const d of DECISIONS) byBasis[d.basis] = (byBasis[d.basis] || 0) + 1;
console.log("RESLIDE re_derived=" + slideStats.slid + " refused=" + slideStats.refused + " rows_rekeyed=" + slideStats.rekeyed +
  " by_address=" + slideStats.rekeyAddr + " by_token=" + slideStats.rekeyToken + " spans_grew=" + slideStats.grew +
  " decisions=" + DECISIONS.length + " discloses=" + DISCLOSES.length);
console.log("ROWMAP base=" + addrStats.base + " base_rev=" + BASE_REV + " old_rows=" + addrStats.oldRows +
  " same_place=" + addrStats.unmoved + " shifted=" + addrStats.shifted + " unidentifiable=" + addrStats.lost +
  " dup_triples=" + addrStats.dup + " current_rows=" + (lines.length - 1));
for (const r of slideStats.reasons.slice(0, 10)) console.log("NEEDS-READ " + r);
{
  // The slide has to recover a number it was given wrong, and it has to refuse to invent one. Both are tested against
  // real files: a decision is copied with every number pushed 250 lines off its true place, and the settled copy must
  // land back on the original token; a decision whose anchor is a line repeated through the file must be refused
  // rather than placed at whichever occurrence happens to be closest. Row re-keying is tested on a coordinate the
  // register spells on exactly one row, so a wrong row number must be corrected rather than reported as absent.
  const snap = { ...slideStats, reasons: slideStats.reasons.slice() };
  let recovered = 0, refused = 0, rekeyed = 0, detail = "", rekeyDetail = "", stableCarrier = 0;
  for (const d of DECISIONS) {
    const B = d.file ? bodyOf(d.file) : null;
    if (!B || !(d.checks || []).length) continue;
    const uniq = d.checks.every(([, w]) => occurrences(d.file, w).length === 1);
    if (!uniq || recovered >= 2) continue;
    const stale = { ...d, to: shiftToken(d.to, 250) || d.to, checks: d.checks.map(([l, w]) => [l + 250, w]) };
    const back = settle(stale, "decision");
    if (back.to === d.to && JSON.stringify(back.checks) === JSON.stringify(d.checks)) recovered++;
    else if (!detail) detail = "R" + d.row + " got [" + back.to + "] want [" + d.to + "]";
  }
  // Comma-list pairing is tested in both directions against a real file: a list pushed 120 lines off must land back on
  // its authored token, and the same list with its anchors written in the wrong order must be refused, not paired to
  // whichever number the scan reached first.
  let pairOk = 0, pairRefused = 0, pairCand = 0, pairDetail = "no comma-list entry with unique anchors exists";
  for (const d of DECISIONS) {
    const B = d.file ? bodyOf(d.file) : null;
    if (!B || !(d.checks || []).length) continue;
    const tt = tokenTail(d.to);
    const rr = tt ? spansOf(tt.tail) : [];
    if (rr.length < 2 || d.checks.length !== rr.length) continue;
    if (d.checks.some(([, w]) => occurrences(d.file, w).length !== 1)) continue;
    pairCand++;
    if (!pairOk) {
      const stale = { ...d, to: shiftToken(d.to, 120) || d.to, checks: d.checks.map(([l, w]) => [l + 120, w]) };
      const back = settle(stale, "decision");
      if (back.to === d.to) pairOk = 1;
      else pairDetail = "R" + d.row + " recovered [" + back.to + "] want [" + d.to + "]";
    }
    if (pairOk && !pairRefused) {
      const before = slideStats.reasons.length;
      const swapped = { ...d, checks: [d.checks[d.checks.length - 1], ...d.checks.slice(0, d.checks.length - 1)] };
      const r2 = settle(swapped, "decision");
      if (r2.slid === undefined && /would be a guess/.test(slideStats.reasons.slice(before).join(" "))) pairRefused = 1;
      else pairDetail = "swapped R" + d.row + " slid=" + r2.slid + " why=" + slideStats.reasons.slice(before).join(" ").slice(0, 60);
    }
    if (pairOk && pairRefused) break;
  }
  const freq = new Map();
  const probeFile = (DECISIONS.find((d) => d.file && bodyOf(d.file)) || {}).file;
  const PB = bodyOf(probeFile) || [];
  for (const l of PB) { const t = trim(l); if (t.length > 2) freq.set(t, (freq.get(t) || 0) + 1); }
  const common = [...freq.entries()].filter(([, n]) => n >= 3).sort((a, b) => b[1] - a[1])[0];
  let amb = "no repeated line found to probe";
  if (common) {
    // A repeated line quoted at one of its own real occurrences verifies where it stands and never reaches the slide, so
    // the planted cite has to be wrong about the line number: that is the state in which the instrument must decline to
    // pick whichever of the 141 occurrences happens to be closest.
    const wrong = (() => { for (let i = 1; i <= PB.length; i++) if (!trim(PB[i - 1]).includes(common[0])) return i; return 0; })();
    const before = slideStats.reasons.length;
    const r = settle({ row: DECISIONS[0].row, from: DECISIONS[0].from, to: DECISIONS[0].to, file: probeFile, checks: [[wrong, common[0]]] }, "decision");
    const why = slideStats.reasons.slice(before).join(" ");
    refused = r.slid === undefined && /no anchor text is unique/.test(why) ? 1 : 0;
    amb = "line=" + wrong + " occ=" + common[1] + " slid=" + (r.slid === undefined ? "no" : r.slid) + " why=" + why.slice(0, 70);
  }
  const single = DECISIONS.find((d) => {
    const want = norm(d.from);
    let n = 0;
    for (let i = 1; i < lines.length; i++) if (norm(lines[i - 1] || "").includes(want)) n++;
    return n === 1 && d.checks && d.checks.length && (d.checks || []).every(([, w]) => { const B = bodyOf(d.file) || []; return B.length ? occurrences(d.file, w).length === 1 : false; });
  });
  if (single) {
    const trueRow = lines.findIndex((l, i) => i > 0 && norm(l).includes(norm(single.from))) + 1;
    // The token search is the fallback for a row the base revision cannot name at all, so the planted stale number is
    // taken past the last base row. It used to be another decision's row number, but the Help address now outranks
    // content by design, and a decision the address can place must never be re-pointed by whichever row happens to
    // spell its coordinate - that is how one topic's repair lands on another topic's evidence.
    const unmapped = Math.max(...addresses().keys()) + 3;
    if (unmapped !== trueRow) {
      slideStats.reasons = snap.reasons;
      const r = settle({ ...single, row: unmapped, to: shiftToken(single.to, 250) || single.to, checks: single.checks.map(([l, w]) => [l + 250, w]) }, "decision");
      rekeyed = r.row === trueRow && r.to === single.to ? 1 : 0;
      rekeyDetail = "unmapped_row=" + unmapped + " trueRow=" + trueRow + " landed=" + r.row;
    }
  }
  // Falsification of the defect this revision fixed: when the Help address and the coordinate's carrier row disagree,
  // the address must win. Content-first resolution walked to whichever row still spelled the drifted number, which is
  // how a landed repair re-pointed itself at an unrelated topic ("Admin Menu" vs "Setting the Industry Type", both
  // spelling ":288 AdministrationPreferences"). The planted probe takes a shifted decision - one whose base row maps to
  // a different current row - and gives it a coordinate that is spelled on exactly one OTHER row.
  let stable = 0, stableDetail = "no shifted decision available";
  {
    const shifted = DECISIONS.find((d) => { const a = addresses().get(Number(d.row)); return a && a !== Number(d.row) && d.checks && d.checks.length; });
    if (shifted) {
      const anchor = addresses().get(Number(shifted.row));
      const other = DECISIONS.find((d) => d !== shifted && d.from && norm(d.from) !== norm(shifted.from) && (() => {
        let c = 0, at = 0;
        for (let i = 1; i < lines.length; i++) if (hitsOf(cell(i), d.from).length) { c++; at = i; }
        return c === 1 && at !== anchor ? (stableCarrier = at, true) : false;
      })());
      if (other) {
        slideStats.reasons = snap.reasons;
        const r = settle({ ...shifted, from: other.from, to: other.to }, "decision");
        stable = r.row === anchor && r.row !== stableCarrier ? 1 : 0;
        stableDetail = "shifted R" + shifted.row + "->addr R" + anchor + " carrier R" + stableCarrier + " landed R" + r.row;
      } else stableDetail = "shifted R" + shifted.row + " but no uniquely-spelled foreign coordinate to plant";
    }
  }
  // The live instance of the same property, reported for the record: decisions whose address row has already been
  // repaired while another row still carries the old number.
  let tempt = 0, temptHold = 0;
  for (const d of DECISIONS) {
    if (tempt >= 3) break;
    const a = addresses().get(Number(d.row));
    if (!a || hitsOf(cell(a), d.from).length) continue;
    let others = 0;
    for (let i = 1; i < lines.length; i++) if (i !== a && hitsOf(cell(i), d.from).length) others++;
    if (!others) continue;
    tempt++;
    if (settle(d, "decision").row === a) temptHold++;
  }
  // The address key has to fix what no coordinate key can: a decision whose token is spelled on two or more rows (or
  // on none, because the merge reworded the sentence) is ambiguous or hopeless for the token search, and settle must
  // still land it on the row its Help address names today.
  let addrCaught = 0, addrDetail = "no ambiguous-token decision found";
  for (const d of DECISIONS) {
    const trueRow = addresses().get(Number(d.row));
    if (!trueRow || trueRow === Number(d.row)) continue;
    const w = norm(d.from);
    let carriers = 0;
    for (let i = 2; i < lines.length; i++) if (w && rowNorm(i).includes(w)) carriers++;
    if (carriers === 1) continue;
    const r = settle({ ...d, row: Number(d.row) }, "decision");
    if (r.row === trueRow) { addrCaught = 1; addrDetail = "R" + d.row + "->R" + trueRow + " carriers=" + carriers; break; }
    addrDetail = "R" + d.row + " (carriers=" + carriers + ") landed R" + r.row + " want R" + trueRow;
  }
  // The historical-mention guard must be able to fire. The plant takes a coordinate the register quotes as a stale
  // anchor - the same entry the disclosure leg keeps untouched - and asks the rewrite leg to renumber it. The rewrite
  // leg has to refuse with the historical reason, while the disclosure leg reports no red for that very coordinate:
  // the guard is proved to discriminate between the two legs, not to reject everything that mentions drift.
  let histCaught = 0, histDetail = "no HISTORICAL MENTION disclosure in the table";
  {
    const hist = SETTLED_DISCLOSES.find((d) => String(d.why || "").startsWith("HISTORICAL MENTION"));
    if (hist) {
      const probe = evaluate([{ row: hist.row, from: hist.token, to: shiftToken(hist.token, 120) || hist.token, file: hist.file, checks: [] }]);
      histCaught = probe.red.some((s) => s.startsWith("historical-mention R" + hist.row)) ? 1 : 0;
      histDetail = "R" + hist.row + " [" + hist.token + "] reds=" + probe.red.length + " first=" + (probe.red[0] || "none").slice(0, 46);
    }
  }
  const statsClean = slideStats.slid === snap.slid && slideStats.refused === snap.refused && slideStats.rekeyed === snap.rekeyed &&
    slideStats.rekeyAddr === snap.rekeyAddr && slideStats.rekeyToken === snap.rekeyToken;
  slideStats.slid = snap.slid; slideStats.refused = snap.refused; slideStats.rekeyed = snap.rekeyed;
  slideStats.rekeyAddr = snap.rekeyAddr; slideStats.rekeyToken = snap.rekeyToken;
  slideStats.grew = snap.grew; slideStats.reasons = snap.reasons;
  console.log("CONTROL slide_recovers_moved_anchor=" + (recovered ? "ok" : "RED " + detail) + " recovered=" + recovered +
    " slide_refuses_ambiguous=" + (refused ? "ok" : "RED") + " ambiguous_probe=" + amb +
    " row_rekey_corrected=" + (rekeyed ? "ok " + rekeyDetail : "RED " + rekeyDetail) +
    " address_beats_carrier=" + (stable ? "ok " + stableDetail : "RED " + stableDetail) +
    " landed_rows_holding=" + temptHold + "/" + tempt +
    " historical_mention_refused=" + (histCaught ? "ok " + histDetail : "RED " + histDetail) +
    " address_row_corrected=" + (addrCaught ? "ok " + addrDetail : "RED " + addrDetail) +
    " comma_pair_recovers=" + (pairOk ? "ok" : "RED") + " comma_pair_refuses=" + (pairRefused ? "ok" : "RED") +
    " comma_candidates=" + pairCand + (pairOk && pairRefused ? "" : " detail=" + pairDetail) +
    " stats_not_polluted=" + (statsClean ? "RED(wrote)" : "ok"));
  if (!recovered || !refused || !rekeyed || !addrCaught || !stable || !pairOk || !pairRefused || !histCaught) throw new Error("the anchor slide cannot both recover a moved cite and refuse an invented one");
}
console.log("REPAIR decisions=" + DECISIONS.length + " rows=" + new Set(DECISIONS.map((d) => d.row)).size +
  " occurrences=" + run.replaced + " already_applied=" + run.applied + " pending=" + run.perRow.size +
  " anchor_checks=" + run.checked + " red=" + run.red.length +
  " " + Object.entries(byBasis).sort((a, b) => b[1] - a[1]).map((k) => k.join("=")).join(" "));
console.log("DISCLOSE measured_unchanged=" + DISCLOSES.length + " rows=" + new Set(DISCLOSES.map((d) => d.row)).size +
  " anchor_checks=" + drun.checked + " red=" + drun.red.length);
for (const r of allRed.slice(0, 30)) console.log("RED " + r);
if (allRed.length) { console.log("TOPIC-REPAIR RED failures=" + allRed.length); process.exit(1); }
// The next census round has to know which coordinates this table already owns. Rebuilding that list by hand is how a
// repaired coordinate quietly comes back as "uncovered", so the table itself exports it: "to" is the spelling the
// register carries after --apply, "from" the one it carried before.
const emitAt = process.argv.indexOf("--emit");
if (emitAt > 0) {
  const p = process.argv[emitAt + 1];
  if (!p) throw new Error("--emit needs a path");
  const rows = SETTLED.map((d) => ["decision", d.row, d.from, d.to].join("\t"))
    .concat(SETTLED_DISCLOSES.map((d) => ["disclose", d.row, d.token, d.token].join("\t")));
  writeFileSync(path.resolve(p), "kind\trow\tfrom\tto\n" + rows.join("\n") + "\n", "latin1");
  console.log("EMIT covered=" + rows.length + " decisions=" + DECISIONS.length + " discloses=" + DISCLOSES.length + " wrote=" + p);
}
if (mode === "apply") {
  if (!run.perRow.size) {
    console.log("APPLY skipped: every decision is already landed in the register (already_applied=" + run.applied + "); nothing written");
    process.exit(0);
  }
  let edits = 0;
  for (const [row, ds] of run.perRow) {
    const cols = lines[row - 1].split("\t");
    for (const d of ds) {
      const before = cols[EV];
      cols[EV] = replaceHits(before, d.from, d.to);
      if (cols[EV] === before) throw new Error("decision wrote nothing on row " + row);
      edits++;
    }
    const next = cols.join("\t");
    if (next.split("\t").length !== lines[row - 1].split("\t").length) throw new Error("column count changed on row " + row);
    lines[row - 1] = next;
  }
  for (const d of SETTLED) {
    const left = hitsOf(cell(d.row), d.from).length;
    if (left) { console.log("RED residue R" + d.row + " " + d.from + " x" + left); process.exit(1); }
  }
  if (lines.length !== raw.split(/\r?\n/).length) throw new Error("line count changed");
  writeFileSync(path.join(repo, REG), lines.join(EOL), "latin1");
  console.log("APPLIED decisions=" + DECISIONS.length + " replacements=" + edits + " rows=" + run.perRow.size +
    " eol=" + (EOL === "\r\n" ? "crlf" : "lf") + " bytes=" + Buffer.byteLength(lines.join(EOL), "latin1"));
} else {
  console.log("TOPIC-REPAIR ok (nothing written; pass --apply to rewrite the register)");
}
