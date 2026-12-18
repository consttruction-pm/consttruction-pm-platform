// CB-43 register-row citation gate. Row 131 of help-toolbar-parity.tsv and toolbar-verdicts.tsv (Tools > Store Period
// Performance) carries 43 unique corpus/code coordinates and six "printed p.N of M" claims. A line number that merely exists
// proves nothing - the drift this unit repaired cited apps/web/src/main.ts:2943, a line that exists and is an unrelated
// comment - so every check below names the TEXT that must sit at the address, and the gate also refuses any coordinate
// the row cites that this script has not resolved (an edited-in citation cannot pass silently).
// The gate pins both halves of the unit: the row's sentences about the shipped toolbar entry, and the entry itself in
// apps/web/src/workspace-toolbar-registry.ts, so a ledger that says "the button exists" cannot survive a rebase that
// drops the button.
// Help's corpus is hard-wrapped, so a quote may straddle two lines; spanText() joins and collapses whitespace before
// matching, and one planted control proves that without the join the phrase would be missed.
//
//   node store-period-performance-row-cites.mjs                     # gate the row as it stands
//   CB43_ROW_PROVE=1 node store-period-performance-row-cites.mjs    # planted falsifications must all fire
// Exit: 0 = every citation resolves, 1 = at least one red, 2 = an input is unreadable or below its floor.
import { readFileSync, existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";
// Portable: resolve the checkout this copy lives in, so another worktree or a CI runner measures its own tree.
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "..");
if (!existsSync(repo + "/apps/web/package.json") || !existsSync(repo + "/docs/qa/tools/v26-help-parity-audit")) {
  console.log("ROW_CITES ABORT: repo root " + repo + " is not the parity-audit checkout"); process.exit(2);
}
const ENG = "docs/reference/help/engineering-v26/pages.txt";
const ADM = "docs/reference/help/administration-v26/pages.txt";
const LED = "docs/qa/tools/v26-help-parity-audit";
const PARITY = LED + "/help-toolbar-parity.tsv";
const VERDICTS = LED + "/toolbar-verdicts.tsv";
const read = (p) => { try { return readFileSync(repo + "/" + p, "utf8").split(/\r?\n/); } catch { return null; } };
const eng = read(ENG); const adm = read(ADM);
// A silently unreadable corpus would report every Help quote as absent and read like a product finding.
if (!eng || eng.length < 40000) { console.log("ROW_CITES ABORT: " + ENG + " unreadable or below its 40000-line floor"); process.exit(2); }
if (!adm || adm.length < 3000) { console.log("ROW_CITES ABORT: " + ADM + " unreadable or below its 3000-line floor"); process.exit(2); }
const head = spawnSync("git", ["-C", repo, "rev-parse", "HEAD"], { encoding: "utf8" }).stdout.trim();
const at = (L, n) => (L && L[n - 1] !== undefined ? L[n - 1] : "");
// spanText joins Help's hard wraps: ":36760-:36761" is one sentence split over two corpus lines.
const spanText = (L, a, b) => L.slice(a - 1, b).map((l) => l.trim()).join(" ").replace(/\s+/g, " ");

// ---- the row, found by each ledger's own key ----
const pIdx = read(PARITY).map((l, i) => (l.split("\t")[2] === "Tools > Store Period Performance" ? i : -1)).filter((i) => i >= 0);
const vIdx = read(VERDICTS).map((l, i) => (l.split("\t")[1] === "Store Period Performance" ? i : -1)).filter((i) => i >= 0);
const rows = [];
const say = (m) => rows.push(m);
say("parity_rows=" + pIdx.length + " verdict_rows=" + vIdx.length + " at_line=" + (pIdx[0] + 1) + "/" + (vIdx[0] + 1));
if (pIdx.length !== 1 || vIdx.length !== 1) { console.log("ROW_CITES ABORT: the row is not unique in one of the ledgers"); process.exit(2); }
const pc = read(PARITY)[pIdx[0]].split("\t");
const vc = read(VERDICTS)[vIdx[0]].split("\t").map((c) => c.replace(/\r$/, ""));
const reason = vc[4] || "";
let red = 0;
const check = (label, ok, detail) => { say((ok ? "  ok   " : "  RED  ") + label + (detail ? " :: " + String(detail).replace(/\s+/g, " ").slice(0, 66) : "")); if (!ok) red += 1; return ok; };

// ---- tier A: the row's own columns ----
check("menu path", pc[2] === "Tools > Store Period Performance", pc[2]);
check("printed_page=76 with help_line=5916 (corpus index, not the footer)", pc[1] === "76" && pc[5] === "5916", pc[1] + "/" + pc[5]);
check("help_shortcut cell is empty", pc[4] === "", JSON.stringify(pc[4]));
check("verdict PARTIAL in both ledgers", pc[12] === "PARTIAL" && vc[2] === "PARTIAL", pc[12] + "/" + vc[2]);
check("cubi_command", vc[3] === "tools.period-performance" && pc[13] === "tools.period-performance", vc[3] + "/" + pc[13]);
check("reason byte-identical across ledgers", pc[15] === reason, "parity_len=" + pc[15].length + " verdict_len=" + reason.length);
check("the stale dispatch claim is gone", !/dispatched \(apps\/web\/src\/main\.ts:2943\)/.test(reason), "");
check("period templates appears once, inside the repair sentence", (reason.match(/period templates/g) || []).length === 1 && /built from "period templates", a phrase with 0 occurrences/.test(reason), "count=" + (reason.match(/period templates/g) || []).length);

// ---- code citations ----
const mainTs = read("apps/web/src/main.ts");
const shell = read("apps/web/src/workspace-desktop-shell.ts");
const registry = read("apps/web/src/workspace-toolbar-registry.ts");
const periodActuals = read("apps/web/src/workspace-period-actuals.ts");
const progress = read("apps/web/src/workspace-progress.ts");
const routes = read("src/construction_pm/http/project_lifecycle_routes.py");
for (const [name, L, floor] of [["main.ts", mainTs, 3000], ["workspace-desktop-shell.ts", shell, 2000], ["workspace-toolbar-registry.ts", registry, 300], ["workspace-period-actuals.ts", periodActuals, 200], ["workspace-progress.ts", progress, 500], ["project_lifecycle_routes.py", routes, 5000]]) {
  if (!L || L.length < floor) { console.log("ROW_CITES ABORT: " + name + " unreadable or below its " + floor + "-line floor"); process.exit(2); }
}
const CODE = [
  [mainTs, 4101, 'case "tools.period-performance": {', "dispatch case"],
  [mainTs, 4108, "pendingDesktopFocusSelector", "focus selector"],
  [mainTs, 4109, 'activateWindow("progress")', "progress activation"],
  [shell, 990, '"tools.period-performance": "o"', "Alt-T, O chord"],
  [shell, 1702, 'id: "tools.period-performance"', "Tools menu row"],
  [shell, 1702, "Store Period Performance", "menu label Help uses"],
  [progress, 885, "data-progress-period-actuals", "retained Progress section"],
  [periodActuals, 11, '"p6-activity-period-actual-api.v1"', "api version literal"],
  [periodActuals, 109, "export function periodActualsPath", "path helper"],
  [routes, 2703, '/p6/financial-periods', "period list endpoint"],
  [routes, 2703, 'method == "GET"', "period list is a GET"],
  [routes, 8988, '"/p6/activity-period-actuals"', "period actual write family"],
  [routes, 8997, 'prefix = "/p6/activity-period-actuals"', "prefix of that family"],
];
for (const [L, n, token, label] of CODE) check("code " + label + " @:" + n, at(L, n).includes(token), at(L, n).trim());
// The repaired row says :2943 is unrelated. It must stay unrelated, and the line must have content (otherwise the
// claim is an artefact of a short read).
check("main.ts:2943 is not the dispatch", !at(mainTs, 2943).includes("period-performance"), at(mainTs, 2943).trim());
check("the overlay comment the stale citation pointed at now sits at main.ts:3060", at(mainTs, 3060).includes("overlay") && !at(mainTs, 3060).includes("period-performance"), at(mainTs, 3060).trim());
check("main.ts:2943 has moved off that comment and holds other text", !at(mainTs, 2943).includes("overlay") && !at(mainTs, 2943).includes("period-performance"), at(mainTs, 2943).trim());
const STALE_ADDR = ["main.ts:3951", "main.ts:3958", "main.ts:3959", "shell.ts:952", "shell.ts:1639", "routes.py:2458", "routes.py:8696", "routes.py:8705"];
check("no pre-merge code address survives in the row", STALE_ADDR.every((s) => !reason.includes(s)), STALE_ADDR.filter((s) => reason.includes(s)).join(",") || "clean");
const toolsCmdCount = registry.filter((l) => l.includes('cmd("tools.')).length;
const entryLines = (lines) => lines.filter((l) => l.includes('cmd("tools.period-performance"'));
// Layer 1 of this unit ships the toolbar entry, so the row's absence sentence is gone and these pins are what keep the
// two ledgers honest about a file that other line-5 units edit: a count, an identity, and the three facts the button
// has to carry for Help's Ch.2 row to be true (the label, the target, and no window restriction).
check("registry holds 13 tools commands", toolsCmdCount === 13, "count=" + toolsCmdCount);
check("registry holds exactly one entry for this command", entryLines(registry).length === 1, "grep=" + entryLines(registry).length);
const ENTRY = [
  ["Help's leaf as the English label", 'cmd("tools.period-performance", { en: "Store Period Performance"'],
  ["Help's leaf as the Persian label", 'fa: "ذخیرهٔ عملکرد دوره"'],
  ["the command the menu row and chord already run", 'run("tools.period-performance")'],
  ["membership in the Tools family", '["tools", "schedule"]'],
  ["the icon the shell already maps", '"progress"'],
];
for (const [label, token] of ENTRY) {
  check("registry entry " + label, entryLines(registry).length === 1 && entryLines(registry)[0].includes(token), token);
}
check("the entry is not window-restricted", entryLines(registry).length === 1 && !entryLines(registry)[0].includes("windows:"), "no windows: key");
// "no derivation contract" is a zero, and a zero needs a positive control: the phrase the route file does use has to
// count nonzero in the same scan, or the absence says nothing about the reader.
const routeText = routes.join("\n");
check("the period-actual route family really is served", /activity-period-actuals/.test(routeText), "positive control");
check("no period-performance route exists", /period-performance/.test(routeText) === false, "hits=0 expected");
const apiFile = read("src/construction_pm/p6_activity_period_actual_api.py");
if (!apiFile || apiFile.length < 60) { console.log("ROW_CITES ABORT: p6_activity_period_actual_api.py unreadable or below its 60-line floor"); process.exit(2); }
const apiText = apiFile.join("\n");
check("the period-actual API stores caller-supplied values only", /def create\(/.test(apiText) && /def (delete|update)\(/.test(apiText) === false, "create/get/list");

// ---- Help citations, each resolved to the text at its own address ----
const HELP = [
  [eng, 36751, 36751, "Store Period Performance dialog box", "dialog heading"],
  [eng, 36726, 36726, "Chapter 14", "dialog chapter heading"],
  [eng, 36775, 36775, "Page 170 of 187", "dialog footer"],
  [eng, 36751, 36763, "for any open project", "dialog scope"],
  [eng, 36751, 36763, "Double-click to open the Select Financial Period dialog in which you can select a predefined financial period", "financial-period field (wrapped)"],
  [eng, 36751, 36763, "Store Now: Click to store period performance for the selected projects", "store-now field"],
  [eng, 35818, 35818, "Select Financial Period dialog box", "picker heading"],
  [eng, 35831, 35831, "Page 151 of 187", "picker footer"],
  [eng, 35818, 35826, "You can only select one financial period at a time", "picker single-select"],
  [eng, 35818, 35826, "Period Name: Displays the name of each defined period", "picker column"],
  [eng, 35825, 35826, "You can skip periods when storing period performance", "picker skip bullet (wrapped)"],
  [eng, 24117, 24117, "Post actual amounts for a period", "procedure heading"],
  [eng, 24089, 24089, "Chapter 11", "procedure chapter heading"],
  [eng, 24137, 24137, "Page 23 of 31", "procedure footer"],
  [eng, 24118, 24119, "The Store Period Performance dialog box lists all open projects", "procedure step 1 (wrapped)"],
  [eng, 24122, 24123, "financial periods defined in the financial period calendar assigned to the project", "procedure step 2 (wrapped)"],
  [eng, 24128, 24130, "(regardless of the data date or Actual Start dates)", "procedure step 4 (wrapped)"],
  [eng, 24128, 24130, "sets Actual This Period values to zero", "procedure step 4 zeroing"],
  [eng, 24164, 24166, "Store Period Performance and Add/Edit Activities Except Relationships project privileges", "privilege note (wrapped)"],
  [eng, 24169, 24170, "If any open project is read only or checked out, the Store Period Performance menu option is disabled", "read-only note (wrapped)"],
  [eng, 24171, 24172, "You do not have to store period performance sequentially", "skip note (wrapped)"],
  [eng, 2183, 2183, "Alt-T, O", "keyboard chord row"],
  [eng, 2183, 2183, "Store Period Performance", "keyboard chord label"],
  [eng, 2170, 2170, "Chapter 2", "keyboard table chapter"],
  [eng, 2226, 2226, "Page 16 of 93", "keyboard table footer"],
  [eng, 5916, 5920, "Opens the Store", "toolbar row text"],
  [eng, 5916, 5920, "Period Performance", "toolbar row target"],
  [eng, 5911, 5911, "Chapter 2", "toolbar table chapter"],
  [eng, 5969, 5969, "Page 77 of 93", "toolbar table footer"],
  [adm, 3594, 3594, "Store Period Performance option", "profile privilege heading"],
  [adm, 3596, 3598, "track an actual this period value", "profile privilege body"],
  [adm, 3600, 3600, "Edit Period Performance option", "following privilege option"],
  [adm, 3610, 3610, "Page 12 of 21", "privilege page footer"],
];
for (const [L, a, b, needle, label] of HELP) {
  const hay = a === b ? at(L, a) : spanText(L, a, b);
  check("help " + label + " @" + a + (b !== a ? "-" + b : ""), hay.includes(needle), needle);
}
const countIn = (L, re) => L.filter((l) => re.test(l)).length;
check('Help never says "period template"', countIn(eng, /period template/i) === 0, "hits=" + countIn(eng, /period template/i));
check("the row states that zero", reason.includes("0 occurrences in the engineering corpus"), "");

// ---- every coordinate the row cites has to be one this gate resolved, and every page claim has to match ----
const RESOLVED = new Set([4101, 4108, 4109, 990, 1702, 885, 11, 109, 2703, 8988, 8997, 2943, 3060,
  36751, 36763, 36726, 36775, 36760, 35818, 35825, 35826, 35831, 24117, 24133, 24089, 24137, 24118, 24119, 24122, 24123, 24128, 24130, 24164, 24166, 24169, 24170, 24171, 24172, 2183, 2170, 2226, 5916, 5920, 5911, 5969, 3594, 3598, 3600, 3610]);
// A coordinate and a span are the same claim, so the sweep works on the unique set: counting both ends of
// "36751-36763" as two coordinates inflated the total and made the planted-coordinate control expect the wrong number.
const coordsIn = (text) => [...new Set([...text.matchAll(/:(\d{2,5})(?:-(\d{2,5}))?/g)].flatMap((m) => [Number(m[1]), Number(m[2] || m[1])]))];
const unresolvedIn = (text) => coordsIn(text).filter((n) => !RESOLVED.has(n));
const cited = [...reason.matchAll(/:(\d{2,5})(?:-(\d{2,5}))?/g)].map((m) => m[1] + (m[2] ? "-" + m[2] : ""));
const unknown = unresolvedIn(reason);
check("row's " + coordsIn(reason).length + " unique coordinates are all resolved", unknown.length === 0, "unresolved=" + unknown.join(","));
const pages = [...reason.matchAll(/printed p\.(\d+) of (\d+)/g)].map((m) => m[1] + "/" + m[2]);
const EXPECTED_PAGES = ["170/187", "23/31", "151/187", "16/93", "77/93", "12/21"];
check("six printed-page claims, exactly the measured footers", pages.length === 6 && EXPECTED_PAGES.every((p) => pages.includes(p)), "found=" + pages.join(","));

// ---- planted falsifications: a pass must be capable of going red ----
if (process.env.CB43_ROW_PROVE === "1") {
  say("--- planted controls ---");
  const planted = [];
  planted.push(["dialog block repointed 1 774 lines up stops being the box", !spanText(eng, 36751 - 1774, 36763 - 1774).startsWith("Store Period Performance dialog box")]);
  planted.push(["admin footer repointed 1 774 lines away is not p.12 of 21", !at(adm, 3610 - 1774).includes("Page 12 of 21")]);
  planted.push(["a fabricated field name is absent from the dialog block", !spanText(eng, 36751, 36763).includes("Financial Period Template:")]);
  planted.push(["a 14th registry entry changes the counted total", registry.concat(['  cmd("tools.planted-entry", { en: "x" }),']).filter((l) => l.includes('cmd("tools.')).length === 14]);
  planted.push(["a duplicate entry for this command trips the uniqueness predicate", entryLines(registry.concat(['  cmd("tools.period-performance", { en: "x" }),'])).length === 2]);
  planted.push(["an entry without the run target trips the target pin", entryLines(registry.filter((l) => !l.includes('run("tools.period-performance")'))).length === 0]);
  planted.push(["a planted route string trips the no-route zero", /period-performance/.test(routeText + '"/p6/period-performance"') === true]);
  planted.push(["a phrase that really exists still counts nonzero", countIn(eng, /Store Period Performance dialog box/) > 0]);
  planted.push(["the overlay comment is at :3060 and nowhere at :2943", at(mainTs, 3060).includes("overlay") && !at(mainTs, 2943).includes("overlay")]);
  // Without spanText, Help's hard wrap would make a true quote fail - so the normalizer itself is under test.
  planted.push(["span joining is what makes the wrapped quote resolve", !at(eng, 36760).includes("select a predefined financial period") && spanText(eng, 36760, 36761).includes("select a predefined financial period")]);
  // The coordinate-accounting sweep must be able to refuse, not just report a count.
  planted.push(["an invented coordinate in the row is refused", unresolvedIn(reason + " (pages.txt:22222)") .length === 1]);
  for (const [label, ok] of planted) { say("  " + (ok ? "control fired   " : "control MISSED  ") + label); if (!ok) red += 1; }
  check("control set ran", planted.length === 11);
}
console.log("head=" + head.slice(0, 9) + " eng_lines=" + eng.length + " adm_lines=" + adm.length + " reason_len=" + reason.length + " unique_coords=" + coordsIn(reason).length + " span_claims=" + cited.length + " tools_cmds=" + toolsCmdCount);
console.log(rows.join("\n"));
console.log(red === 0 ? "ROW_CITES ok head=" + head.slice(0, 9) + " checks=" + rows.length + " red=0" : "ROW_CITES RED=" + red + " of " + rows.length + " readings");
process.exit(red === 0 ? 0 : 1);
