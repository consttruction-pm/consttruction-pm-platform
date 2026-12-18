// Register merge union (line 5): resolve a shared-register conflict against origin/main as a measured row-wise union.
//
// A register conflict with another line is not a contest between two versions of one document. It is two sets of row
// edits, and the question is only whether they overlap. Measured that way on CB-45, where main's TOOLS-005 delivery
// edited the evidence cell of 4 rows while this unit re-anchored coordinates in 67: identical row sets, 82 untouched
// rows, 0 rows where both sides changed the same column. That measurement is what makes a mechanical union correct, and
// this script writes the union only because it made the measurement first. If a row was changed on both sides in the
// same column, the script stops and names it — a hand-picked cell silently deletes the other line's finding, which is
// the one outcome the ownership charter forbids improvising.
//
// The union is per column, not per row: when both sides edited the same row in *different* columns, both edits are
// taken (COLUNION). Only a same-column clash needs a person.
//
// Usage:
//   node register-merge-union.mjs --dry                  verify the staged merge is disjoint without writing
//   node register-merge-union.mjs                        write the union into the worktree
//   node register-merge-union.mjs --ledger=<rel>         a different register (repeatable)
//   node register-merge-union.mjs --column=<name>        the contested column (default: evidence)
//   node register-merge-union.mjs --replay=<merge-ref>   no conflict in progress: rebuild that merge from its two
//                                                        parents and require the result to equal what landed. This is
//                                                        the instrument's only self-test outside a real merge, so the
//                                                        union logic cannot be shipped unexercised.
// Exit: 0 = union written or verified disjoint; 1 = not a disjoint union; 2 = the stage read failed.
import { execFileSync, spawnSync } from "node:child_process";
import { writeFileSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(HERE, "..", "..", "..", "..").replace(/\\/g, "/");
const arg = (k, d) => { const a = process.argv.find((x) => x.startsWith("--" + k + "=")); return a ? a.split("=").slice(1).join("=") : d; };
const DRY = process.argv.includes("--dry");
const COL = arg("column", "evidence");
const LEDGERS = process.argv.filter((a) => a.startsWith("--ledger=")).map((a) => a.split("=").slice(1).join("="));
const targets = LEDGERS.length ? LEDGERS : ["docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv"];
const git = (...a) => execFileSync("git", ["-C", repo, ...a], { encoding: "latin1", maxBuffer: 1 << 28 });
let exitCode = 0;

console.log("UNION repo=" + repo + " head=" + git("rev-parse", "--short", "HEAD").trim() + (DRY ? " dry=1" : ""));
for (const REL of targets) {
  const tag = REL.split("/").pop().replace(".tsv", "");
  const REPLAY = arg("replay", "");
  const refOf = (n) => REPLAY ? (n === 1 ? git("merge-base", REPLAY + "^1", REPLAY + "^2").trim() : REPLAY + "^" + (n === 2 ? 1 : 2)) : ":" + n;
  const stage = (n) => {
    const r = spawnSync("git", ["-C", repo, "show", refOf(n) + ":" + REL], { encoding: "latin1", maxBuffer: 1 << 28 });
    if (r.status !== 0) { console.log("ABORT " + tag + ": no stage " + n + " (" + refOf(n) + ") - is a merge in progress that touches this file, or pass --replay=<merge-ref>?"); process.exit(2); }
    return r.stdout.split(/\r?\n/);
  };
  const B = stage(1), O = stage(2), T = stage(3);
  const landed = REPLAY ? git("show", REPLAY + ":" + REL).split(/\r?\n/) : null;
  const hdr = O[0].split("\t");
  const EV = hdr.indexOf(COL);
  if (EV < 0) { console.log("ABORT " + tag + ": no " + COL + " column"); process.exit(2); }
  if (!(B.length === O.length && O.length === T.length)) {
    console.log("ABORT " + tag + ": row sets differ (base " + B.length + ", ours " + O.length + ", theirs " + T.length + ") - a union would have to place inserted rows");
    process.exit(1);
  }
  let mine = 0, theirs = 0, both = 0, clean = 0, colUnion = 0;
  const out = B.slice();
  for (let i = 1; i < B.length; i++) {
    const bf = B[i].split("\t"), of = O[i].split("\t"), tf = T[i].split("\t");
    if (of.length !== bf.length || tf.length !== bf.length) { console.log("ABORT " + tag + ": R" + i + " field count moved ours=" + of.length + " theirs=" + tf.length + " base=" + bf.length); process.exit(1); }
    if (O[i] === T[i]) { clean++; out[i] = O[i]; continue; }
    const mChanged = O[i] !== B[i], tChanged = T[i] !== B[i];
    if (mChanged && tChanged) {
      // Non-overlapping columns are still safe, so name the columns before refusing: only a row where both sides edited
      // the SAME column is a decision someone has to make.
      const clash = [];
      for (let k = 0; k < bf.length; k++) if (of[k] !== tf[k] && of[k] !== bf[k] && tf[k] !== bf[k]) clash.push(hdr[k] || k);
      if (clash.length) {
        both++;
        console.log("CONFLICT " + tag + " R" + i + " topic=" + JSON.stringify((of[1] || "").slice(0, 44)) + " both sides edited " + JSON.stringify(clash) + " -> not resolved here");
        out[i] = O[i];
        continue;
      }
      const merged = bf.slice();
      for (let k = 0; k < bf.length; k++) { if (of[k] !== bf[k]) merged[k] = of[k]; if (tf[k] !== bf[k]) merged[k] = tf[k]; }
      out[i] = merged.join("\t");
      colUnion++;
      const editedCols = (f) => JSON.stringify(bf.map((x, k) => (f[k] !== bf[k] ? hdr[k] : "")).filter(Boolean));
      console.log("COLUNION " + tag + " R" + i + " ours=" + editedCols(of) + " theirs=" + editedCols(tf));
      continue;
    }
    if (mChanged) { mine++; out[i] = O[i]; } else { theirs++; out[i] = T[i]; }
  }
  console.log("UNION " + tag + " rows=" + (B.length - 1) + " identical=" + clean + " ours_only=" + mine + " theirs_only=" + theirs + " column_unions=" + colUnion + " unresolved=" + both);
  if (both) { console.log(DRY ? "DRY " + tag + " stop_reason=cross-side row conflict" : "REFUSED " + tag + ": a union would delete one line's finding"); exitCode = 1; continue; }
  if (!mine || !theirs) { console.log("RED " + tag + " the union took nothing from one side - the stage read is wrong, not the merge"); exitCode = 1; continue; }
  if (landed) {
    // Replay is the self-test: the union this script derives from the merge's own parents must be the exact register
    // that commit carries. A row-wise union that silently drops a side's edit would still print tidy counts.
    const diffVs = (rows) => {
      let d = 0;
      const where = [];
      for (let i = 0; i < Math.max(rows.length, landed.length); i++) {
        if (rows[i] === landed[i]) continue;
        d++;
        if (where.length < 4) where.push("R" + i + " derived=" + JSON.stringify((rows[i] || "<missing>").slice(0, 40)) + " landed=" + JSON.stringify((landed[i] || "<missing>").slice(0, 40)));
      }
      return { d, where };
    };
    const first = diffVs(out);
    console.log("REPLAY " + tag + " ref=" + REPLAY.slice(0, 9) + " lines_derived=" + out.length + " lines_landed=" + landed.length + " differing=" + first.d);
    for (const w of first.where) console.log("  REPLAY_DIFF " + w);
    if (first.d) { console.log("RED " + tag + " the union this script builds is not the union that landed"); exitCode = 1; continue; }
    console.log("CONTROL " + tag + " replay_matches_landed_union=ok");
    {
      // And the equality guard has to be able to fail: revert one ours-only row to base — precisely the damage a
      // side-losing merge does — and require the same comparison to notice.
      const mutant = out.slice();
      const ri = out.findIndex((l, i) => i > 0 && O[i] !== B[i] && T[i] === B[i]);
      mutant[ri] = B[ri];
      const m = diffVs(mutant);
      console.log("CONTROL " + tag + " planted_dropped_side_detected=" + (m.d ? "ok (R" + ri + " differing=" + m.d + ")" : "RED reverting an ours-only row still matched the landed file"));
      if (!m.d) exitCode = 1;
    }
  }
  {
    // The overlap detector has to be able to fire: overwrite theirs' contested cell on a row only this side changed and
    // require the same predicate to report exactly one clash. Without the plant, a detector that always returns an
    // empty clash list would certify any union.
    const idx = B.findIndex((l, i) => i > 0 && O[i] !== l && T[i] === l);
    if (idx < 0) { console.log("RED " + tag + " control: no ours-only row to plant against"); exitCode = 1; continue; }
    const hostile = T.slice();
    const cells = hostile[idx].split("\t");
    cells[EV] = (cells[EV] || "") + " PLANTED-OTHER-LINE";
    hostile[idx] = cells.join("\t");
    let caught = 0;
    for (let i = 1; i < B.length; i++) {
      const bf = B[i].split("\t"), of = O[i].split("\t"), tf = hostile[i].split("\t");
      const clash = [];
      for (let k = 0; k < bf.length; k++) if (of[k] !== tf[k] && of[k] !== bf[k] && tf[k] !== bf[k]) clash.push(k);
      if (O[i] !== B[i] && hostile[i] !== B[i] && clash.length) caught++;
    }
    console.log("CONTROL " + tag + " planted_cross_side_edit_caught=" + (caught === 1 ? "ok (R" + idx + ")" : "RED(" + caught + ")"));
    if (caught !== 1) { console.log("RED " + tag + " the overlap detector cannot see a planted cross-side edit"); exitCode = 1; continue; }
  }
  if (DRY || REPLAY) { console.log((DRY ? "DRY" : "REPLAY") + " ok " + tag + " union_is_disjoint (nothing written)"); continue; }
  // The worktree keeps CRLF line endings while the blob stores LF (core.autocrlf on this host); writing LF would turn a
  // row union into a whole-file rewrite and hide the real change in the diff.
  const crlf = ((readFileSync(repo + "/" + REL, "latin1").match(/\r\n/g) || []).length) > 0;
  const body = crlf ? out.join("\r\n") : out.join("\n");
  writeFileSync(repo + "/" + REL, body, "latin1");
  console.log("WROTE " + tag + " bytes=" + Buffer.byteLength(body, "latin1") + " eol=" + (crlf ? "crlf" : "lf") + " lines=" + out.length);
}
console.log(exitCode ? "UNION RED" : "UNION ok");
process.exit(exitCode);
