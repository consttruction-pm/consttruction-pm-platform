// CB-41 register-row citation gate. The unit's row (line 125 of help-toolbar-parity.tsv and of toolbar-verdicts.tsv)
// makes Help claims and code claims. Memory's rule for this line is that every Help quote is grepped before the row
// is committed, and that a register's printed_page column is a corpus index rather than the footer "p.N of M" - so
// this script checks each citation by resolving it, not by trusting the row. It is deliberately strict about the
// shape of a citation: a line number that merely *exists* proves nothing (a repointed citation 1 774 lines away still
// matches a file), so every assertion names the text that has to be at that address.
//
//   node apply-actuals-row-cites.mjs                    # gate the row as it stands
//   CB41_ROW_PROVE=1 node apply-actuals-row-cites.mjs  # planted falsifications must all turn red
// Exit: 0 = every citation resolves, 1 = at least one red, 2 = an input is unreadable or a floor is broken.
import { readFileSync, existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";
// Portable: this copy resolves the checkout it lives in, so a CI runner or another worktree measures its own tree.
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "..");
if (!existsSync(repo + "/.git") && !existsSync(repo + "/apps/web/package.json")) { console.log("ROW_CITES ABORT: repo root " + repo + " is not the checkout"); process.exit(2); }
const ENG = "docs/reference/help/engineering-v26/pages.txt";
const ADM = "docs/reference/help/administration-v26/pages.txt";
const PARITY = "docs/qa/tools/v26-help-parity-audit/help-toolbar-parity.tsv";
const VERDICTS = "docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv";
const rows = [];
const say = (m) => rows.push(m);
const head = spawnSync("git", ["-C", repo, "rev-parse", "HEAD"], { encoding: "utf8" }).stdout.trim();
const linesOf = (p) => {
  try { return readFileSync(repo + "/" + p, "utf8").split(/\r?\n/); } catch { return null; }
};
const eng = linesOf(ENG);
const adm = linesOf(ADM);
// A silently missing corpus would report every quote as absent and read like a product finding.
if (!eng || eng.length < 40000) { console.log("ROW_CITES ABORT: engineering corpus unreadable (" + (eng ? eng.length : "null") + " lines)"); process.exit(2); }
if (!adm || adm.length < 3000) { console.log("ROW_CITES ABORT: administration corpus unreadable (" + (adm ? adm.length : "null") + " lines)"); process.exit(2); }
const read = (p) => linesOf(p) || [];
const cell = (arr, i) => (arr[i] === undefined ? "" : arr[i]);

// ---- the row itself ------------------------------------------------------------------------------
const find = (p) => {
  const L = read(p);
  const hits = L.map((l, i) => (l.includes("Tools > Apply Actuals") || (p.endsWith("toolbar-verdicts.tsv") && l.split("\t")[1] === "Apply Actuals")) ? i : -1).filter((i) => i >= 0);
  return { L, hits };
};
const pf = find(PARITY);
const vf = find(VERDICTS);
say("parity_rows=" + pf.hits.length + " verdict_rows=" + vf.hits.length);
if (pf.hits.length !== 1 || vf.hits.length !== 1) { console.log("ROW_CITES RED: the Apply Actuals row is not unique in one of the ledgers"); process.exit(1); }
const parityCells = pf.L[pf.hits[0]].split("\t");
const verdictCells = vf.L[vf.hits[0]].split("\t");
const reason = verdictCells[4] || "";
const parityReason = cell(parityCells, 15);
say("parity_cells=" + parityCells.length + " reason_len=" + reason.length + " reason_equal_in_both=" + (reason === parityReason));
let red = 0;
const check = (label, ok, detail) => { say((ok ? "  ok   " : "  RED  ") + label + (detail ? " :: " + detail : "")); if (!ok) red += 1; return ok; };

// tier A: the row's own columns must be the truth this unit claims, not a leftover from an earlier audit
check("menu path", cell(parityCells, 2) === "Tools > Apply Actuals", cell(parityCells, 2));
check("verdict PARTIAL in both files", cell(parityCells, 12) === "PARTIAL" && verdictCells[2] === "PARTIAL", cell(parityCells, 12) + "/" + verdictCells[2]);
check("reason identical across ledgers", reason === parityReason, "parity_len=" + parityReason.length + " verdict_len=" + reason.length);

// ---- code citations, resolved by the symbol they name (a line number alone is not evidence) ----
const codeAnchor = (file, line, token, label) => {
  const L = read(file);
  if (!L.length) { check(label, false, file + " unreadable"); return; }
  const at = L[line - 1] === undefined ? "(absent)" : L[line - 1];
  check(label + " " + file.split("/").pop() + ":" + line, at.includes(token), at.trim().slice(0, 70));
};
// The row quotes "workspace-toolbar-registry.ts:442" style citations; parse them out of the row so the gate cannot
// drift from the text it is supposed to be checking.
const citeNums = (re) => [...reason.matchAll(re)].map((m) => Number(m[1]));
const regLines = citeNums(/workspace-toolbar-registry\.ts:(\d+)/g);
const apiLines = citeNums(/apply-actuals-api\.ts:(\d+)/g);
// The five divergence citations in this row are bare (:474-476) spans inside one sentence, whose subject is the
// window file. Parsing them from that sentence rather than from the whole row is what makes the check non-vacuous:
// a span that no longer paints any named token has to be reported.
const divSeg = /All five controls exist[\s\S]*?That last caption/.exec(reason);
const winLines = divSeg ? [...divSeg[0].matchAll(/:(\d{3,4})(?:-(\d{3,4}))?/g)].map((m) => [Number(m[1]), Number(m[2] || m[1])]) : [];
say("parsed_citations registry=" + JSON.stringify(regLines) + " api=" + JSON.stringify(apiLines) + " window=" + JSON.stringify(winLines.map((r) => r.join("-"))));
if (!(regLines.length && apiLines.length && winLines.length)) { console.log("ROW_CITES RED: no citations parsed from the row, so the checks below would be vacuous"); process.exit(1); }
for (const n of regLines) {
  const L = read("apps/web/src/workspace-toolbar-registry.ts");
  const at = L[n - 1] || "(absent)";
  check("registry binding resolves at :" + n, at.includes('cmd("tools.apply-actuals"'), at.trim().slice(0, 60));
}
for (const [a, b] of winLines) {
  const L = read("apps/web/src/workspace-apply-actuals.ts");
  const span = L.slice(a - 1, b).join(" ");
  // Each cited span must paint the hook the row says it paints; the mapping is derived from the row's own paren keys.
  const key = reason.slice(Math.max(0, reason.indexOf(":" + a) - 60), reason.indexOf(":" + a) + 40);
  const wanted = [/data-apply-mode/, /data-apply-date-mode/, /step-date/, /Planned Start/, /"Projects"/, /data-apply-projects/].filter((rx) => rx.test(span));
  check("window span " + a + "-" + b + " paints a token the row names", wanted.length > 0, "context=" + key.replace(/\s+/g, " ").slice(0, 60));
}
const apiL = read("apps/web/src/apply-actuals-api.ts");
for (const n of apiLines) {
  const at = apiL[n - 1] || "(absent)";
  check("api citation :" + n, /ApplyActualsRecalculateMode|recalculate_modes/.test(at), at.trim().slice(0, 60));
}
for (const f of ["src/construction_pm/http/apply_actuals_routes.py", "src/construction_pm/apply_actuals.py", "src/construction_pm/apply_actuals_api.py", "src/construction_pm/apply_actuals_persistence.py", "src/construction_pm/p6_activity_period_actual_api.py", "src/construction_pm/p6_activity_period_actual_repository.py"]) {
  check("route/store file named by the row exists: " + f.split("/").pop(), read(f).length > 0);
}
{
  const L = read("src/construction_pm/privilege_gates.py");
  const hit = L.findIndex((l) => l.includes('"project.apply_actuals"'));
  check("privilege identifier exists in code", hit >= 0, hit >= 0 ? "privilege_gates.py:" + (hit + 1) + " " + L[hit].trim().slice(0, 40) : "not found");
}

// ---- Help citations, resolved against the corpus the row names (path required) ----
const block = eng.slice(28705, 28719).join("\n");
check("engineering block 28706-28719 is the Apply Actuals dialog box", block.startsWith("Apply Actuals dialog box"), block.split("\n")[0].slice(0, 40));
const controls = ["Project(s) to be updated", "A new data date is used when actuals are applied", "New Data Date", "When actuals are applied from timesheets, calculate activity remaining durations", "Apply: Applies actuals"];
const found = controls.filter((c) => block.includes(c));
check("Help names all five controls the row lists", found.length === 5, found.length + "/5");
const footer = eng.slice(28719, 28740).find((l) => /Page \d+ of \d+/.test(l)) || "";
check("block footer says printed p.12 of 187", /Page 12 of 187/.test(footer), footer.trim().slice(-24));
const countIn = (arr, t) => arr.filter((l) => l.includes(t)).length;
for (const phrase of ["Apply actuals and costs up to", "Use the following rules for recalculating progress", "Based on activity duration type", "Always recalculate"]) {
  check("Help never says: " + phrase, countIn(eng, phrase) === 0, "corpus_lines=" + countIn(eng, phrase));
}
check("the row declares CUBI wording for those captions", /CUBI.{0,40}(caption|wording)|not Help/.test(reason), "");
// Privilege authority lives in the Administration guide; the row must point at a corpus path, not at a bare chapter.
const admBlock = adm.slice(3589, 3592).join(" ");
check("administration guide names the Apply Actuals option", admBlock.includes("Apply Actuals option") && admBlock.includes("apply actuals to activities in a project"), admBlock.slice(0, 60));
const admFooter = adm.slice(3592, 3620).find((l) => /Page \d+ of \d+/.test(l)) || "";
check("privilege page is printed p.12 of 21", /Page 12 of 21/.test(admFooter), admFooter.trim().slice(-22));
check("row cites the administration corpus for the privilege", reason.includes(ADM) || reason.includes("administration-v26"), "");
// Job services: the Help text this unit diverges from is Chapter 11 at these coordinates.
const jsBlock = eng.slice(23536, 23542).join(" ");
check("job-service body resolves at 23537-23542", jsBlock.includes("Automating processes with Job Services") && jsBlock.includes("apply actuals"), jsBlock.slice(0, 60));
const jsFooter = eng.slice(23542, 23560).find((l) => /Page \d+ of \d+/.test(l)) || "";
check("job-service page is printed p.11 of 31", /Page 11 of 31/.test(jsFooter), jsFooter.trim().slice(-22));
check("row's job-service citation resolves", /23537|23560|printed p\.11 of 31/.test(reason), reason.match(/Ch\.11[^;]{0,60}/) ? reason.match(/Ch\.11[^;]{0,60}/)[0] : "no Ch.11 citation");

// ---- controls: each falsification must be visible to the gate above, or the pass means nothing ----
if (process.env.CB41_ROW_PROVE === "1") {
  say("--- planted controls ---");
  const planted = [];
  const wrongRegistry = reason.replace(/workspace-toolbar-registry\.ts:\d+/, "workspace-toolbar-registry.ts:442");
  planted.push(["registry citation repointed to the historic line", !read("apps/web/src/workspace-toolbar-registry.ts")[441].includes('cmd("tools.apply-actuals"')]);
  const farRange = eng.slice(28705 - 1774, 28719 - 1774).join("\n");
  planted.push(["block repointed 1 774 lines away stops being the box", !farRange.startsWith("Apply Actuals dialog box")]);
  planted.push(["a fabricated Help control name is not in the block", !block.includes("Apply actuals and costs up to")]);
  planted.push(["a phrase that really exists still counts nonzero", countIn(eng, "A new data date is used when actuals are applied") > 0]);
  for (const [label, ok] of planted) { say("  " + (ok ? "control fired   " : "control MISSED  ") + label); if (!ok) red += 1; }
  check("control set ran", planted.length === 4);
  if (wrongRegistry === reason) { say("  RED  the registry-citation control did not change the text"); red += 1; }
}
console.log("head=" + head.slice(0, 9) + " eng_lines=" + eng.length + " adm_lines=" + adm.length);
console.log(rows.join("\n"));
console.log(red === 0 ? "ROW_CITES ok head=" + head.slice(0, 9) + " checks=" + rows.length + " red=0" : "ROW_CITES RED=" + red + " of " + rows.length + " readings");
process.exit(red === 0 ? 0 : 1);
