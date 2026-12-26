// Register coordinate repair (line 5 / CB-44), the write side of register-coordinate-drift.mjs.
//
// Every decision below came from measuring the shipped tree, not from the census verdict: register-coordinate-drift.mjs
// screens coordinates and proposes where an anchor sits, then each coordinate was adjudicated by reading the cited
// line and the declaration the register sentence claims. Some flagged coordinates were confirmed CORRECT and are
// deliberately absent from this table (workspace-find.ts:208 findDialogMarkup, workspace-replace.ts:279
// mountWorkspaceReplaceDialog, apply-actuals-api.ts:39, dissolve_routes.py:35-38 owns(), global_change_api.py:134
// SUPPORTED_SUBJECTS, project_lifecycle_routes.py:8696 and :8705, p6_code_repository.py:33/:76-81/:80/:99-100,
// workspace-presentation.ts:479, workspace-schedule-check.ts:53-106,
// workspace-progress.ts:885, workspace-period-actuals.ts:11/:109, shell:952 the period-performance chord,
// main.ts:3951 the store-actuals dispatch, and the historical pin registry.ts:148 "at 27d78bd7a").
//
// One entry left that list on 2026-12-25: global-change-contract.ts:208 was recorded as correct, but row 124's
// sentence names the message entry for GLOBAL_CHANGE_SUBJECT_UNSUPPORTED, and line identity puts that at :215 in the
// pre-CB-68 file and :217 after CB-68 added two codes above it (:208 was GLOBAL_CHANGE_DEFINITION_PLAN_ID_REQUIRED in
// both). No DECISIONS entry ever wrote that coordinate, so it is corrected in the register row itself rather than here.
//
// Two extra classes are repaired here that a line-only census cannot see:
//   * shorthand continuation cites ("rail row :1665", "the command row at :288") inherit the file of the previous
//     coordinate in the same sentence, so they never appear as a coordinate to the path:line regex;
//   * bare "pages.txt:NNNN" cites name no corpus, and six corpora ship a pages.txt on this tree, so the citation
//     cannot be checked at all until the corpus is written into it. Each qualification below states the corpus and,
//     where the register quotes Help, the literal that was found in that corpus at that line.
//
// Usage:
//   node register-coordinate-repair.mjs [repo-root] --apply     write the repaired register
//   node register-coordinate-repair.mjs [repo-root] --check     verify the repaired register (exit 1 on any failure)
// Exit: 0 = requested mode passed, 1 = an anchor assertion failed (nothing is written in that case).
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(process.argv.slice(2).find((a) => !a.startsWith("--")) || path.join(here, "..", "..", "..", "..")).replace(/\\/g, "/");
const mode = process.argv.includes("--apply") ? "apply" : "check";
const REG = "docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv";

const SH = "apps/web/src/workspace-desktop-shell.ts";
const RG = "apps/web/src/workspace-toolbar-registry.ts";
const MN = "apps/web/src/main.ts";
const ENG = "docs/reference/help/engineering-v26/pages.txt";
const ADM = "docs/reference/help/administration-v26/pages.txt";
const UGD = "docs/reference/help/user-guide-v26/pages.txt";

// row, old (byte-exact literal inside that row's reason cell), new, file the new coordinate points at, and the text
// that must sit on the cited line(s) of that file. anchor null = the change is a corpus/path qualification whose
// content was verified by the size rule and by reading the cited window.
// Re-anchored 2026-12-17 on the merged head: every target below was located by LINE IDENTITY - the exact text the old
// coordinate pointed at in a361b145c, searched for in the current file - not by the anchor's nearest hit. The two
// differences matter and are why an anchor-only repair is unsafe: /p6/codes occurs six times, and the nearest hit to
// the stale cite is the GET branch at 10329 while the cited line is the POST branch, which is now 10361.
const DECISIONS = [
  { row: 3, old: MN + ":2374", new: MN + ":3352", file: MN, anchor: 'case "edit.export-excel"' },
  { row: 6, old: SH + ":999", new: SH + ":1164", file: SH, anchor: 'id: "file.check-in"' },
  { row: 6, old: "workspace-toolbar-registry.ts:236", new: "workspace-toolbar-registry.ts:251", file: RG, anchor: 'cmd("project.check-in"' },
  { row: 6, old: "engineering-v26/pages.txt:27271", new: ENG + ":27271", file: ENG, anchor: null },
  { row: 7, old: SH + ":1010", new: SH + ":1175", file: SH, anchor: 'id: "file.check-out"' },
  { row: 7, old: "workspace-toolbar-registry.ts:235", new: "workspace-toolbar-registry.ts:250", file: RG, anchor: 'cmd("project.check-out"' },
  { row: 7, old: "pages.txt:27169", new: ENG + ":27169", file: ENG, anchor: null },
  { row: 9, old: RG + ":287", new: RG + ":326", file: RG, anchor: 'cmd("enterprise.users"' },
  { row: 11, old: MN + ":2355", new: MN + ":3326", file: MN, anchor: 'case "admin.preferences"' },
  { row: 13, old: "src/construction_pm/administration_api.py:462-582", new: "src/construction_pm/administration_api.py:573-695", file: "src/construction_pm/administration_api.py", anchor: "def currencies" },
  // Re-anchored 2026-12-17 on the merged head: administration_application.py gained 10 lines above this def, so the
  // landed :909 fell out of the +-3 window. Target proved by line identity, not by the anchor alone - the exact old
  // line "def currency_conversion(" occurs once in the current file, at 919. Chain: 797 -> 909 (this table's first
  // adjudication) -> 919 (source movement since).
  { row: 13, old: "src/construction_pm/administration_application.py:909", new: "src/construction_pm/administration_application.py:919", file: "src/construction_pm/administration_application.py", anchor: "def currency_conversion" },
  { row: 13, old: "pages.txt:30247-30249", new: ENG + ":30247-30249", file: ENG, anchor: null },
  { row: 18, old: MN + ":2366", new: MN + ":3290", file: MN, anchor: 'case "tools.activity-codes"' },
  { row: 28, old: "src/construction_pm/http/project_lifecycle_routes.py:10203", new: "src/construction_pm/http/project_lifecycle_routes.py:10361", file: "src/construction_pm/http/project_lifecycle_routes.py", anchor: "/p6/codes" },
  { row: 29, old: "project_lifecycle_routes.py:10203", new: "project_lifecycle_routes.py:10361", file: "src/construction_pm/http/project_lifecycle_routes.py", anchor: "/p6/codes" },
  { row: 29, old: "user-guide-v26 pages.txt:3641-3668", new: UGD + ":3641-3668", file: UGD, anchor: "Create project codes" },
  { row: 51, old: MN + ":2269", new: MN + ":3251", file: MN, anchor: "documentationHref" },
  { row: 58, old: "src/construction_pm/http/production_composition.py:1304-1307", new: "src/construction_pm/http/production_composition.py:1315-1318", file: "src/construction_pm/http/production_composition.py", anchor: "build_dissolve_routes" },
  // The cell's second, bare cite "and :1315" predates this table (CB-44 moved the :1263 half and left it), and the
  // whole block shifted +11 again. Read plainly - "mounted at ... and :N" - it names the mount registration, which is
  // the line "dissolve_routes," inside the routes tuple; that line was 1366 at a361b145c and is 1377 now. Renumbering
  // it to the +11 neighbour instead (1326) would land on _build_project_checker_routes, which the sentence does not
  // claim. Verified by line identity: "dissolve_routes," occurs once at 1377 and nowhere near 1326.
  { row: 58, old: " and :1315", new: " and :1377", file: "src/construction_pm/http/production_composition.py", anchor: "dissolve_routes," },
  { row: 58, old: "src/construction_pm/http/wsgi.py:163-171", new: "src/construction_pm/http/wsgi.py:156-172", file: "src/construction_pm/http/wsgi.py", anchor: "def _dispatch(" },
  { row: 58, old: "the command row at :288", new: "the command row at :295", file: RG, anchor: 'cmd("edit.dissolve"' },
  { row: 58, old: SH + ":698", new: SH + ":1343", file: SH, anchor: 'id: "edit.dissolve"' },
  { row: 58, old: "the toolbar title at :1711", new: "the toolbar title at :1819", file: SH, anchor: 'id: "toolbar.dissolve"' },
  { row: 58, old: "pages.txt:4779-4783", new: ENG + ":4779-4783", file: ENG, anchor: null },
  { row: 58, old: "pages.txt:11287-11288", new: ENG + ":11287-11288", file: ENG, anchor: null },
  { row: 58, old: "pages.txt:11328-11331", new: ENG + ":11328-11331", file: ENG, anchor: null },
  { row: 74, old: SH + ":360", new: SH + ":752", file: SH, anchor: "obs: {" },
  { row: 75, old: MN + ":2774", new: MN + ":2996", file: MN, anchor: "collectFindHits" },
  { row: 75, old: SH + ":1179", new: SH + ":1303", file: SH, anchor: 'id: "edit.find"' },
  { row: 75, old: "pages.txt:3011-3015", new: ENG + ":3011-3015", file: ENG, anchor: "Opens the Find dialog box" },
  { row: 75, old: "pages.txt:5056-5060", new: ENG + ":5056-5060", file: ENG, anchor: null },
  { row: 75, old: "pages.txt:2089", new: ENG + ":2089", file: ENG, anchor: "Alt-E, F" },
  { row: 75, old: "pages.txt:3016-3025", new: ENG + ":3016-3025", file: ENG, anchor: "Tip" },
  { row: 75, old: "pages.txt:5061-5069", new: ENG + ":5061-5069", file: ENG, anchor: null },
  { row: 76, old: "apps/web/src/workspace-find.ts:242-291", new: "apps/web/src/workspace-find.ts:253-291", file: "apps/web/src/workspace-find.ts", anchor: "clearWorkspaceFindSession" },
  { row: 76, old: MN + ":3027", new: MN + ":3259", file: MN, anchor: 'case "edit.find-next"' },
  { row: 76, old: MN + ":861", new: MN + ":999", file: MN, anchor: "clearWorkspaceFindSession()" },
  { row: 76, old: "pages.txt:3026-3029", new: ENG + ":3026-3029", file: ENG, anchor: "Find Next" },
  { row: 76, old: "pages.txt:5070-5073", new: ENG + ":5070-5073", file: ENG, anchor: null },
  { row: 76, old: "pages.txt:2090", new: ENG + ":2090", file: ENG, anchor: "Alt-E, N" },
  { row: 76, old: "pages.txt:3016-3025", new: ENG + ":3016-3025", file: ENG, anchor: "Tip" },
  { row: 76, old: "pages.txt:5061-5069", new: ENG + ":5061-5069", file: ENG, anchor: null },
  { row: 77, old: SH + ":1188", new: SH + ":1312", file: SH, anchor: 'id: "edit.replace"' },
  { row: 77, old: "rail row :1665", new: "rail row :1814", file: SH, anchor: 'id: "toolbar.replace"' },
  { row: 77, old: MN + ":3043", new: MN + ":3275", file: MN, anchor: 'case "edit.replace"' },
  { row: 77, old: "pages.txt:3030-3032", new: ENG + ":3030-3032", file: ENG, anchor: "Replaces text found in" },
  { row: 77, old: "pages.txt:5074-5076", new: ENG + ":5074-5076", file: ENG, anchor: null },
  { row: 82, old: MN + ":2257", new: SH + ":3045", file: SH, anchor: 'case "dialog.bars"' },
  { row: 90, old: MN + ":2264", new: MN + ":3241", file: MN, anchor: 'case "file.print"' },
  { row: 91, old: SH + ":656", new: SH + ":1206", file: SH, anchor: 'id: "file.print-preview"' },
  { row: 93, old: "pages.txt:5320-5325", new: ENG + ":5320-5325", file: ENG, anchor: null },
  { row: 95, old: MN + ":2200 selection model", new: MN + ":3886 the pane toggle of the one Activities window", file: MN, anchor: 'case "view.top-table"' },
  { row: 105, old: "workspace-toolbar-registry.ts:225", new: "workspace-toolbar-registry.ts:241", file: RG, anchor: 'cmd("project.set-default"' },
  { row: 105, old: "workspace-desktop-shell.ts:847", new: "workspace-desktop-shell.ts:923", file: SH, anchor: '"project.set-default": "p"' },
  { row: 105, old: MN + ":3008-3019", new: MN + ":3149-3159", file: MN, anchor: 'case "project.set-default"' },
  { row: 105, old: "workspace-desktop-shell.test.ts:586-590", new: "workspace-desktop-shell.test.ts:580-604", file: "apps/web/src/workspace-desktop-shell.test.ts", anchor: "Set Default Project" },
  { row: 105, old: "pages.txt:5453-5465", new: ENG + ":5453-5465", file: ENG, anchor: null },
  { row: 115, old: SH + ":364", new: SH + ":2106", file: SH, anchor: 'id: "shortcut.commit"' },
  { row: 116, old: MN + ":2265", new: MN + ":3125", file: MN, anchor: 'case "workspace.refresh"' },
  { row: 119, old: "apps/web/src/workspace-dialogs.ts:1314-1427", new: "apps/web/src/workspace-dialogs.ts:1337-1450", file: "apps/web/src/workspace-dialogs.ts", anchor: "scheduleCheckDialogMarkup" },
  { row: 119, old: "workspace-toolbar-registry.ts:417", new: "workspace-toolbar-registry.ts:455", file: RG, anchor: 'cmd("tools.check-schedule"' },
  { row: 119, old: "pages.txt:5735", new: ENG + ":5735", file: ENG, anchor: null },
  // Re-anchored 2026-12-25 on the CB-68 tree: the command row sits 56 lines below where the 2026-12-17 re-anchor put
  // it (:483), the drift having accumulated from the tool-rail and first-run families that landed since (#2638, #2735,
  // then #2801 for the last +7), so the landed cite fell far outside the +-3 window. Line identity again, not the
  // nearest hit: cmd("tools.global-change" occurs exactly once in the current file, at 539.
  // CB-69 moved it again on 2026-12-25: the tools.progress-spotlight command block landed 15 lines above it in the
  // same family, so the row was re-anchored by line identity to 554 and the verdict text carries that cite.
  { row: 124, old: "workspace-toolbar-registry.ts:435", new: "workspace-toolbar-registry.ts:554", file: RG, anchor: 'cmd("tools.global-change"' },
  { row: 124, old: "pages.txt:5798-5807", new: ENG + ":5798-5807", file: ENG, anchor: null },
  { row: 125, old: "workspace-toolbar-registry.ts:442", new: "workspace-toolbar-registry.ts:490", file: RG, anchor: 'cmd("tools.apply-actuals"' },
  { row: 125, old: "pages.txt:5812-5821", new: ENG + ":5812-5821", file: ENG, anchor: null },
  { row: 126, old: SH + ":367", new: SH + ":762", file: SH, anchor: "autoReorg:" },
  { row: 131, old: "pages.txt:36751-36763", new: ENG + ":36751-36763", file: ENG, anchor: "Store Period Performance" },
  { row: 131, old: "pages.txt:24117-24133", new: ENG + ":24117-24133", file: ENG, anchor: null },
  { row: 131, old: "pages.txt:35818-35825", new: ENG + ":35818-35825", file: ENG, anchor: null },
  { row: 131, old: "pages.txt:2183", new: ENG + ":2183", file: ENG, anchor: "Alt-T, O" },
  { row: 131, old: "pages.txt:5916-5920", new: ENG + ":5916-5920", file: ENG, anchor: null },
  { row: 131, old: "administration-v26 pages.txt:3594-3598", new: ADM + ":3594-3598", file: ADM, anchor: "Store Period Performance option" },
  { row: 139, old: "pages.txt:29789", new: ENG + ":29789", file: ENG, anchor: null },
  { row: 139, old: "pages.txt:3252-3253", new: ENG + ":3252-3253", file: ENG, anchor: null },
];

const fileLines = new Map();
function linesOf(rel) {
  if (!fileLines.has(rel)) {
    let v = null;
    try { v = readFileSync(path.join(repoRoot, rel), "latin1").split(/\r?\n/); } catch { v = null; }
    fileLines.set(rel, v);
  }
  return fileLines.get(rel);
}
// A coordinate may be a single line or a range; the anchor must appear somewhere in that span, widened by +-3,
// because Help tables and code blocks both wrap.
function anchorOk(rel, coord, anchor) {
  const lines = linesOf(rel);
  if (!lines) return "file-unreadable:" + rel;
  const nums = String(coord).match(/\d+/g).map(Number);
  const lo = Math.max(1, nums[0] - 3);
  const hi = Math.min(lines.length, (nums.length > 1 ? Math.max(...nums) : nums[0]) + 3);
  for (let i = lo; i <= hi; i++) if ((lines[i - 1] || "").includes(anchor)) return "ok";
  return "anchor-missing";
}

const raw = readFileSync(path.join(repoRoot, REG), "latin1");
const parts = raw.split(/(\r?\n)/);
// Keep each row's own terminator: this host checks files out with core.autocrlf, and rewriting terminators would
// turn a coordinate repair into a whole-file diff.
const rows = [];
for (let i = 0; i < parts.length; i += 2) rows.push({ text: parts[i], eol: parts[i + 1] ?? "" });
const header = rows[0].text.split("\t");
const REASON = header.indexOf("reason");
if (REASON < 0) { console.log("REPAIR-BROKEN: no reason column in " + REG); process.exit(1); }

const failures = [];
const planned = rows.map((r) => r.text);
let applied = 0, landed = 0;
for (const d of DECISIONS) {
  if (d.skip) continue;
  const idx = d.row - 1;
  const cur = planned[idx];
  if (cur === undefined) { failures.push("row " + d.row + " does not exist"); continue; }
  const f = cur.split("\t");
  const cell = f[REASON] || "";
  if (mode === "apply") {
    const n = cell.split(d.old).length - 1;
    // Idempotence, tested against the NEW literal first rather than the old one. Many rows below qualify a corpus path
    // ("pages.txt:27271" -> "docs/reference/help/engineering-v26/pages.txt:27271"), so the repaired cite ENDS with the
    // drifted literal: once the row is landed, split(old) still counts one hit, and a naive "exactly one old literal,
    // so replace it" pass rewrites the repaired cell again and yields the double prefix
    // "engineering-v26/docs/reference/help/engineering-v26/pages.txt:27271". Measured live: a second --apply wrote 35
    // of 75 decisions, 30 of them corrupted, and the file had to come back from HEAD. A cell that already carries
    // d.new is history, never a rewrite target - and it still falls through to the anchor check below, which is what
    // detects NEW drift in a row whose repair landed.
    const rewritten = cell.includes(d.new);
    if (rewritten) {
      landed++;
      applied++;
      if (n && !d.new.includes(d.old)) failures.push("row " + d.row + " carries the repaired cite " + JSON.stringify(d.new) + " and " + n + " loose copy/copies of the drifted " + JSON.stringify(d.old));
    } else if (n === 1) {
      f[REASON] = cell.replace(d.old, d.new);
      planned[idx] = f.join("\t");
      applied++;
    } else {
      failures.push("row " + d.row + ' carries neither the drifted literal ' + JSON.stringify(d.old) + " (matched " + n + ") nor the repaired cite " + JSON.stringify(d.new));
      continue;
    }
  } else {
    if (!cell.includes(d.new)) { failures.push("row " + d.row + " does not carry the repaired cite " + JSON.stringify(d.new)); continue; }
    if (cell.includes(d.old) && !d.new.includes(d.old)) { failures.push("row " + d.row + " still carries the drifted cite " + JSON.stringify(d.old)); continue; }
    applied++;
  }
  const coord = String(d.new.match(/:(\d+(?:\s*[-–]\s*\d+)?)$/)?.[1] || d.new.split(":").pop());
  // Two strengths of verification. With an anchor the decision is re-measured against the cited line (or the cited
  // span widened by +-3): the register sentence's own claim has to be sitting there. Without an anchor - the corpus
  // qualifications whose literal the row does not quote - the honest floor is that the numbered line exists in the
  // corpus that is now named, which is still falsifiable and still catches a wrong corpus.
  const lines = d.file ? linesOf(d.file) : null;
  const inRange = lines && (() => { const nums = String(coord).match(/\d+/g).map(Number); return Math.max(...nums) <= lines.length - 1; })();
  const written = !d.file ? "no-file" : d.anchor ? anchorOk(d.file, coord, d.anchor) : inRange ? "line-exists" : "beyond-end-of-file";
  if (written !== "ok" && written !== "line-exists") {
    // A red that says only "anchor-missing" forces the next reader to re-derive the whole repair by hand, which is how
    // a drifted cite survives two rounds of attention. Name the candidate lines here: every line of the cited file
    // that carries the anchor, so the re-anchor is a choice made against evidence rather than a guess at a shift.
    let where = "";
    if (d.anchor && lines) {
      const at = [];
      for (let i = 0; i < lines.length; i++) if ((lines[i] || "").includes(d.anchor)) at.push(i + 1);
      where = " anchor_now_at=" + (at.length ? JSON.stringify(at.slice(0, 8)) + (at.length > 8 ? "+" + (at.length - 8) : "") : "none");
    }
    failures.push("row " + d.row + " new cite " + d.new + " -> " + written + " in " + d.file + where);
  }
}
if (failures.length) {
  for (const x of failures) console.log("REPAIR-RED: " + x);
  console.log(mode.toUpperCase() + " failures=" + failures.length + " verified_before_failure=" + applied + "/" + DECISIONS.filter((x) => !x.skip).length);
  process.exit(1);
}
if (mode === "apply") {
  const out = planned.map((t, i) => t + (rows[i].eol ?? "")).join("");
  if (out === raw) { console.log("REPAIR no-op: the register already carries every repaired coordinate"); process.exit(0); }
  writeFileSync(path.join(repoRoot, REG), out, "latin1");
  console.log("REPAIR applied decisions=" + applied + " newly_written=" + (applied - landed) + " already_landed=" + landed + " rows_touched=" + new Set(DECISIONS.filter((d) => !d.skip && d.row).map((d) => d.row)).size + " bytes=" + raw.length + "->" + out.length);
} else {
  console.log("REPAIR_CHECK ok decisions=" + applied + " anchor_verified=" + DECISIONS.filter((d) => d.anchor).length +
    " corpus_line_verified=" + DECISIONS.filter((d) => !d.anchor).length + " (every new coordinate re-measured against the tree)");
}
process.exit(0);
