// Delivery scope (line 5): prove, on the exact tree being committed, that a register-repair unit is a documentation
// repair and nothing else — which paths moved, that both registers moved only inside their citation column, that every
// derived table is byte-identical to what its generator produces, and that a hand-edited witness row changed by exactly
// the literals it was supposed to change.
//
// Why a bundle instead of reading `git status`: register rows are single TSV lines, so a status flip and a coordinate
// renumber look identical in a diffstat, and a generated table can go stale without ever appearing in the diff. That is
// exactly how CB-39's landed row broke `build-toolbar-parity.mjs --check` after its own repair. Every leg below is
// falsifiable on its own, and each carries a planted counterexample, because a guard that cannot fire certifies nothing.
//
// Usage:
//   node delivery-scope.mjs                     measure the unit against merge-base(HEAD, origin/main)
//   node delivery-scope.mjs <ref>               against an explicit pre-unit ref (e.g. the merge-base you pinned)
// Exit: 0 = every leg green, 1 = a leg went red (the red lines are printed before exiting).
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(HERE, "..", "..", "..", "..").replace(/\\/g, "/");
const DIR = "docs/qa/tools/v26-help-parity-audit";
const git = (...a) => execFileSync("git", ["-C", repo, ...a], { encoding: "latin1", maxBuffer: 1 << 28 });
const red = [];
const ok = (line) => console.log("  ok  " + line);
const bad = (line) => { red.push(line); console.log("  RED " + line); };

// A. ownership boundary. Line 5 owns the shell/toolbar/shortcut catalogue and its own registers; a coordinate repair
// must never reach source, deployment docs, or another line's Help corpus.
const ALLOW = ["docs/qa/"];
const FORBID = [/^src\//, /^apps\//, /^docs\/deploy\//, /^docs\/reference\//, /^tools\//, /^tests?\//];
// Measured against the merge-base with origin/main by default. Once the unit is committed there is no `git status` left
// to prove, and the claim that matters is about everything the unit ADDED to main; uncommitted paths are folded in so
// the same script also works mid-round.
const BASE = (process.argv[2] || git("merge-base", "HEAD", "origin/main")).trim();
const changedPaths = [...new Set([
  ...git("diff", "--name-only", BASE + "..HEAD").split(/\r?\n/).filter(Boolean),
  ...git("status", "--porcelain").split(/\r?\n/).filter(Boolean).map((l) => l.slice(3).trim().replace(/^"|"$/g, "")),
])];
console.log("SCOPE repo=" + repo + " head=" + git("rev-parse", "--short", "HEAD").trim());
console.log("BASE " + BASE.slice(0, 9) + " (merge-base with origin/main unless given)");
const paths = changedPaths;
console.log("PATHS modified=" + paths.length);
for (const p of paths) {
  if (FORBID.some((re) => re.test(p))) bad("forbidden path moved: " + p);
  else if (!ALLOW.some((a) => p.startsWith(a))) bad("path outside the declared allowlist: " + p);
  else ok(p);
}
if (!paths.length) bad("nothing is modified - this bundle would prove nothing");

// B. column scoping, shared by both registers with their own citation column name.
function scopeRegister(rel, citeCol) {
  // "head" below is the pre-unit side: what main already carries. Comparing the worktree to it, rather than to HEAD,
  // keeps this script meaningful after the repair is committed.
  const head = git("show", BASE + ":" + rel).split(/\r?\n/);
  const work = readFileSync(repo + "/" + rel, "latin1").split(/\r?\n/);
  const tag = rel.split("/").pop();
  if (head.length !== work.length) { bad(tag + " line count moved " + head.length + " -> " + work.length); return; }
  const cols = head[0].split("\t");
  const CI = cols.indexOf(citeCol);
  if (CI < 0) { bad(tag + " has no " + citeCol + " column"); return; }
  let changed = 0, citeOnly = 0, other = 0, fieldMoved = 0;
  const offenders = [];
  const statusWords = /(?:^|[\s|])(VERIFIED|BLOCKED|PARTIAL|UNVERIFIED|DOCUMENTED DIVERGENCE|GAP)(?:$|[\s|,])/gi;
  let statusDrift = 0;
  for (let i = 0; i < head.length; i++) {
    const a = head[i].split("\t"), b = work[i].split("\t");
    if (head[i] === work[i]) continue;
    changed++;
    if (a.length !== b.length) { fieldMoved++; offenders.push("line " + (i + 1) + " fields " + a.length + " -> " + b.length); continue; }
    let diff = 0;
    for (let k = 0; k < a.length; k++) if (a[k] !== b[k]) { diff++; if (k !== CI) offenders.push("line " + (i + 1) + " field " + (cols[k] || k)); }
    if (diff === 1 && a.filter((_, k) => k !== CI).join("\t") === b.filter((_, k) => k !== CI).join("\t")) citeOnly++;
    else other++;
    const sa = (a[CI].match(statusWords) || []).sort().join(",");
    const sb = (b[CI].match(statusWords) || []).sort().join(",");
    if (sa !== sb) { statusDrift++; offenders.push("line " + (i + 1) + " verdict words " + sa + " -> " + sb); }
  }
  const crlfWork = (readFileSync(repo + "/" + rel, "latin1").match(/\r\n/g) || []).length;
  const bareLf = (readFileSync(repo + "/" + rel, "latin1").match(/(^|[^\r])\n/g) || []).length;
  console.log("SCOPE " + tag + " rows=" + (head.length - 1) + " changed=" + changed + " citation_column_only=" + citeOnly +
    " other=" + other + " fields_moved=" + fieldMoved + " verdict_words_moved=" + statusDrift +
    " crlf=" + crlfWork + " bare_lf=" + bareLf);
  if (offenders.length) console.log("  offenders: " + offenders.slice(0, 6).join(" | "));
  if (other || fieldMoved) bad(tag + " changed outside the " + citeCol + " column");
  if (statusDrift) bad(tag + " changed a verdict word, not just a coordinate");
  if (bareLf) bad(tag + " mixes " + bareLf + " bare-LF breaks with " + crlfWork + " CRLF breaks");
  if (!changed) bad(tag + " shows no change - the register edit did not land");
  {
    // The scoper must be able to fire: a fabricated citation-column edit passes silently by design, so plant an edit
    // in the neighbouring column and require the same loop to report exactly one offender. The citation column is
    // often the last one, so the plant target is any *other* column of a row the repair touched — not a column that
    // has to exist to the right of it.
    const fake = work.slice();
    const idx = fake.findIndex((l, i) => i > 0 && l !== head[i] && l.split("\t").length === head[i].split("\t").length);
    if (idx < 0) { bad(tag + " control: no changed row to plant against"); return; }
    const cells = fake[idx].split("\t");
    const target = CI === 0 ? 1 : 0;
    if (target >= cells.length) { bad(tag + " control: the register has no column outside the citation column"); return; }
    cells[target] = cells[target] + " PLANTED";
    fake[idx] = cells.join("\t");
    let caught = 0;
    for (let i = 0; i < head.length; i++) {
      const a = head[i].split("\t"), b = fake[i].split("\t");
      if (a.length !== b.length) { caught++; continue; }
      for (let k = 0; k < a.length; k++) if (a[k] !== b[k] && k !== CI) { caught++; break; }
    }
    if (caught !== 1) bad(tag + " control: planted non-citation edit caught=" + caught);
    else ok(tag + " planted_non_citation_edit_caught=1 (on R" + idx + ", the row the repair touched)");
  }
}
scopeRegister(DIR + "/toolbar-verdicts.tsv", "reason");
scopeRegister(DIR + "/help-topic-verdicts.tsv", "evidence");

// C. every derived table must equal its generator's output on THIS tree, and every citation instrument must re-measure
// green. A stale generated file never shows up as a register diff, which is exactly how a landed row broke --check.
const LEGS = [
  [DIR + "/build-toolbar-parity.mjs", ["--check"], /matches the register: (\d+) Help rows, (\d+) verdicts/],
  [DIR + "/build-help-coverage-matrix.mjs", ["--check"], /coverage ledger matches its inputs: (\d+) Help topics/],
  [DIR + "/register-coordinate-repair.mjs", [".", "--check"], /REPAIR_CHECK ok decisions=(\d+) anchor_verified=(\d+) corpus_line_verified=(\d+)/],
  [DIR + "/topic-coordinate-repair.mjs", [".", "--check"], /REPAIR decisions=(\d+).*pending=(\d+) anchor_checks=(\d+) red=(\d+)/],
  [DIR + "/monitor-thresholds-row-cites.mjs", [], /ROW_CITES ok head=(\S+) checks=(\d+) red=(\d+)/],
];
for (const [f, args, re] of LEGS) {
  const r = spawnSync(process.execPath, [repo + "/" + f, ...args], { cwd: repo, encoding: "latin1", maxBuffer: 1 << 28 });
  const out = (r.stdout || "") + (r.stderr || "");
  const m = out.match(re);
  if (r.status !== 0 || !m) bad(f.split("/").pop() + " exited " + r.status + " or the summary line did not match: " + out.split(/\r?\n/).filter(Boolean).slice(-2).join(" / ").slice(0, 160));
  else ok(f.split("/").pop() + " -> " + m[0].slice(0, 120));
}

// D. the hand-edited witness row. EDITS is the authorised literal list for the current round; a delivery that changes a
// different witness row updates this table rather than relaxing the guard. Everything else in that file must be byte
// identical to main.
{
  const rel = "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv";
  const EDITS = [
    ["project_lifecycle_routes.py:6183 -> threshold_application.py:230", "project_lifecycle_routes.py:6294 -> threshold_application.py:230"],
    ["over 128 harness files", "over 129 harness files (128 at b96c379cb)"],
  ];
  const head = git("show", BASE + ":" + rel).split(/\r?\n/);
  const work = readFileSync(repo + "/" + rel, "latin1").split(/\r?\n/);
  if (head.length !== work.length) bad(rel + " line count moved " + head.length + " -> " + work.length);
  else {
    // A cell change is authorised only if it IS one of the listed literals, applied once, with nothing else in the cell
    // differing. Hoisted so the negative control below runs the same predicate the real loop uses.
    const listed = (a, b) => EDITS.some(([o, n]) => a.includes(o) && b === a.replace(o, n));
    let changedRows = 0, cells = 0;
    for (let i = 0; i < head.length; i++) {
      if (head[i] === work[i]) continue;
      changedRows++;
      const a = head[i].split("\t"), b = work[i].split("\t");
      if (a.length !== b.length) { bad("row " + (i + 1) + " field count moved"); continue; }
      for (let k = 0; k < a.length; k++) if (a[k] !== b[k]) {
        cells++;
        const e = EDITS.find(([o]) => a[k].includes(o));
        if (!e || b[k] !== a[k].replace(e[0], e[1])) bad("row " + (i + 1) + " field " + k + " changed by something other than a listed edit: " + JSON.stringify((a[k] || "").slice(0, 60)));
        else ok("row " + (i + 1) + " field " + k + " -> " + JSON.stringify(e[1]).slice(0, 74));
      }
    }
    console.log("SUITEROW changed_rows=" + changedRows + " changed_cells=" + cells + " listed_edits=" + EDITS.length);
    if (changedRows !== 1) bad("expected the edit to stay inside one register row, got " + changedRows);
    if (cells !== EDITS.length) bad("expected " + EDITS.length + " cells to change, got " + cells);
    {
      // The literal-pair guard has to reject an unlisted change inside the SAME cell it just accepted: here an evidence
      // number is quietly retyped, which is the failure mode a "row was repaired" claim must not hide.
      const ri = head.findIndex((l, i) => i > 0 && l !== work[i]);
      const hc = work[ri] ? work[ri].split("\t").findIndex((c) => c.includes("9,669")) : -1;
      if (ri < 0 || hc < 0) bad("count control: no cell carrying 9,669 in the changed row");
      else {
        const hostile = work[ri].split("\t")[hc].replace("9,669", "9,670");
        const accepted = listed(head[ri].split("\t")[hc], hostile);
        if (accepted) bad("count control: an unlisted renumber was accepted by the literal guard");
        else ok("planted_renumber_in_same_cell_rejected=ok (9,669 -> 9,670 in field " + hc + ")");
      }
    }
  }
}

console.log(red.length ? "DELIVERY-SCOPE RED legs_failed=" + red.length : "DELIVERY-SCOPE ok boundary+columns+generators+row all green");
if (red.length) process.exit(1);
