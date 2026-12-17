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
  { row: 18, from: ":1450-1496", to: ":1450-1495", file: AP, checks: [[1450, "def list_currencies("], [1495, ") -> None: ..."]], basis: "contentshift", note: "block still starts at the cited line; its last authored line measures at 1495" },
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
  { row: 21, from: "src/construction_pm/http/project_lifecycle_routes.py:1527-1605", to: "src/construction_pm/http/project_lifecycle_routes.py:2375-2453", file: PLR, checks: [[2375, "return self._error(400, \"P6_INTERCHANGE_REQUES"], [2453, "auth_context=auth,"]], basis: "contentshift", note: "" },
  { row: 22, from: "apps/web/src/workspace-administration.ts:631", to: "apps/web/src/workspace-administration.ts:411", file: WA, checks: [[411, "/p6/financial-periods"]], basis: "read", note: "the client builds the period path here; 803 is the permission-matrix call" },
  { row: 22, from: "src/construction_pm/http/project_lifecycle_routes.py:1436-1439", to: "src/construction_pm/http/project_lifecycle_routes.py:2503-2506", file: PLR, checks: [[2503, "if method == \"POST\""], [2506, "financial-periods"]], basis: "read", note: "the POST create branch the clause names" },
  { row: 23, from: "apps/web/src/workspace-administration.ts:3398 renderPeriods", to: "apps/web/src/workspace-administration.ts:5947 renderPeriods", file: WA, checks: [[5947, "function renderPeriods(): string {"]], basis: "read", note: "" },
  { row: 23, from: "src/construction_pm/http/project_lifecycle_routes.py:1572-1605", to: "src/construction_pm/http/project_lifecycle_routes.py:2503-2545", file: PLR, checks: [[2503, "if method == \"POST\" and path.startswith(\"/api/projects/\")"], [2545, "return self._json(200, result)"]], basis: "read", note: "the single-period POST branch the clause says origin/main has; 2420-2453 is the calendar PUT handler" },
  { row: 23, from: "src/construction_pm/http/project_lifecycle_routes.py:1580-1639", to: "src/construction_pm/http/project_lifecycle_routes.py:2547-2600", file: PLR, checks: [[2547, "method == \"POST\""], [2585, "self._p6_financial_period_api.batch_create("], [2600, "409, code, \"error.p6.financial_period.overlapping\""]], basis: "read", note: "the batch route, from the path guard through the collision refusal the clause describes" },
  { row: 23, from: "src/construction_pm/p6_financial_period_api.py:117", to: "src/construction_pm/p6_financial_period_api.py:149-164", file: "src/construction_pm/p6_financial_period_api.py", checks: [[149, "def batch_create("], [164, "stored = self.service.create_batch(scope, request)"]], basis: "read", note: "create_batch over save_many is this method; :117 is a dto field" },
  { row: 23, from: "src/construction_pm/privilege_gates.py:413-417", to: "src/construction_pm/privilege_gates.py:489-494", file: PG, checks: [[489, "_rule("], [490, "\"financial-periods\","], [493, "/p6/financial-periods[...]"]], basis: "read", note: "the financial-periods gate rule the clause cites; 473-477 is the calendars rule" },
  { row: 24, from: "apps/web/src/workspace-administration.ts:3398 renderPeriods", to: "apps/web/src/workspace-administration.ts:5947 renderPeriods", file: WA, checks: [[5947, "function renderPeriods(): string {"]], basis: "read", note: "" },
  { row: 24, from: "src/construction_pm/http/project_lifecycle_routes.py:1527-1605", to: "src/construction_pm/http/project_lifecycle_routes.py:2375-2453", file: PLR, checks: [[2375, "return self._error(400, \"P6_INTERCHANGE_REQUES"], [2453, "auth_context=auth,"]], basis: "contentshift", note: "" },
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
  { row: 104, from: "workspace-administration.ts:848-856", to: "workspace-administration.ts:1234-1242", file: WA, checks: [[1234, "if (decimalSeparator === thousandsSeparator) {"], [1242, "isBase: value.is_base,"]], basis: "contentshift", note: "signature slid to 1234-1242 [baseline: main 462856311, the commit this row names, not the blame commit]" },
  { row: 104, from: "workspace-desktop-shell.ts:1062-1082", to: "workspace-desktop-shell.ts:1545-1565", file: SH, checks: [[1545, "label: { en: \"Add activity\", fa: \""], [1565, "{ id: \"project.formula\", label: { en: \"Formula"]], basis: "contentshift", note: "signature slid to 1545-1565 [baseline: main 462856311, the commit this row names, not the blame commit]" },
  { row: 105, from: "apps/web/src/workspace-desktop-shell.ts:1088-1096,1414-1421,2392", to: "apps/web/src/workspace-desktop-shell.ts:1750-1765,2109-2116,3096", file: SH, checks: [[1750, "id: \"help\""], [1765, "id: \"help.about\""], [2109, "{ id: \"shortcut.help\""], [2116, "{ id: \"shortcut.online-help\""], [3096, "command === \"help.about\""]], basis: "read", note: "menu block, catalogue rows, dispatch" },
  { row: 106, from: "apps/web/src/workspace-administration.ts:28-37", to: "apps/web/src/workspace-administration.ts:148-169", file: WA, checks: [[148, "export type AdminPreferences = {"], [169, "};"]], basis: "contentshift", note: "" },
  { row: 111, from: "src/construction_pm/http/project_lifecycle_routes.py:2874-2932", to: "src/construction_pm/http/project_lifecycle_routes.py:3323-3381", file: PLR, checks: [[3323, ")"], [3381, "auth_context=auth,"]], basis: "contentshift", note: "" },
  { row: 112, from: "apps/web/src/main.ts:3888-3898", to: "apps/web/src/main.ts:4174-4184", file: MN, checks: [[4174, "|| patch.fontFamily !== undefined"], [4184, "if (patch.rowHeight !== undefined) table"]], basis: "contentshift", note: "" },
  { row: 112, from: "src/construction_pm/http/project_lifecycle_routes.py:2794-2996", to: "src/construction_pm/http/project_lifecycle_routes.py:3243-3445", file: PLR, checks: [[3243, "except (TypeError, KeyError):"], [3445, "}"]], basis: "contentshift", note: "" },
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
  { row: 18, token: ":826-829", file: AP, checks: [[826, "decimal_separator: str = \".\""], [829, "negative_format: str = \"minus\""]], why: "these lines are the currency appearance defaults the clause enumerates; AdminCurrency, currency_conversion and renderCurrencies belong to its other cites" },
];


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

const run = evaluate(DECISIONS);
const drun = evaluateDisclosures(DISCLOSES);
const allRed = run.red.concat(drun.red);
const byBasis = {};
for (const d of DECISIONS) byBasis[d.basis] = (byBasis[d.basis] || 0) + 1;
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
  const rows = DECISIONS.map((d) => ["decision", d.row, d.from, d.to].join("\t"))
    .concat(DISCLOSES.map((d) => ["disclose", d.row, d.token, d.token].join("\t")));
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
  for (const d of DECISIONS) {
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
