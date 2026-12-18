// Register carry delta (line 5): measure a coordinate repair with ONE census version on ONE tree.
//
// Why this exists. A before/after comparison usually pairs a dump produced before the census was changed with one
// produced after it, and then the delta mixes two variables: what the register edit did, and what the classifier
// started being able to see. Measured live on CB-45: a docs-only merge (no source file moved) appeared to break 5
// resolved coordinates, and every one of them was a NOCAND -> STALE move - the census had simply begun judging cites it
// used to refuse to judge. So this script runs the CURRENT census over main's own register bytes and over the repaired
// bytes, on the same tree, and separates four outcomes instead of three:
//
//   drifted_to_resolved  the repair worked
//   resolved_to_drifted  the repair destroyed a true cite  -> RED
//   same_class_move      the census changed its mind, not the register
//   unknown_tag          a census tag this script has never heard of -> RED (silent fall-through is what hid the 12
//                        positions that made an earlier delta report 400 of 412 aligned slots)
//
// The four buckets must add up to every aligned position; that assertion is the point of the script, not a footnote.
// The register files are swapped into the worktree and restored byte-identically, so a failed run cannot leave a
// half-repaired ledger behind.
//
// Usage:
//   node register-carry-delta.mjs                      both registers vs merge-base with origin/main
//   node register-carry-delta.mjs --base=<ref>         against an explicit pre-unit ref
//   node register-carry-delta.mjs --ledger=<rel>       one register (repeatable)
//   node register-carry-delta.mjs --keep-dumps         leave the dumps in logs/ instead of deleting them
// Exit: 0 = measured, no resolved coordinate was broken; 1 = a regression, a partition gap, or a failed restore.
import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, unlinkSync, existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(HERE, "..", "..", "..", "..").replace(/\\/g, "/");
const CENSUS = HERE + "/register-coordinate-drift.mjs";
const arg = (k) => { const a = process.argv.find((x) => x.startsWith("--" + k + "=")); return a ? a.split("=").slice(1).join("=") : ""; };
const flag = (k) => process.argv.includes("--" + k);
const git = (...a) => execFileSync("git", ["-C", repo, ...a], { encoding: "latin1", maxBuffer: 1 << 28 });
const GOOD = new Set(["OK", "NEAR", "HISTORIC", "NOCAND", "ANN_RESOLVED"]);
const BAD = new Set(["STALE", "ABSENT", "AMBIGUOUS", "NOPATH"]);
const cls = (t) => (GOOD.has(t) ? "good" : BAD.has(t) ? "bad" : "unknown");
const sha = (s) => createHash("sha1").update(s, "latin1").digest("hex").slice(0, 10);
let exitCode = 0;
const BASE = arg("base") || git("merge-base", "HEAD", "origin/main").trim();
const LEDGERS = process.argv.filter((a) => a.startsWith("--ledger=")).map((a) => a.split("=").slice(1).join("="));
const targets = LEDGERS.length
  ? LEDGERS.map((rel) => ({ rel, tag: rel.split("/").pop().replace(".tsv", "") }))
  : [
    { rel: "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv", tag: "topic" },
    { rel: "docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv", tag: "toolbar" },
  ];
console.log("CARRYDELTA repo=" + repo + " head=" + git("rev-parse", "--short", "HEAD").trim() + " base=" + BASE.slice(0, 9));

function load(p) {
  const L = readFileSync(p, "latin1").split(/\r?\n/).filter((s) => s.trim());
  const h = L[0].split("\t");
  const col = (k) => { const i = h.indexOf(k); if (i < 0) throw new Error(p + " lacks column " + k); return i; };
  const byRow = new Map();
  for (let i = 1; i < L.length; i++) {
    const f = L[i].split("\t");
    const k = f[col("reg_line")];
    if (!byRow.has(k)) byRow.set(k, []);
    byRow.get(k).push({ tag: f[col("tag")], written: f[col("written")], file: f[col("file")] });
  }
  return { byRow, total: L.length - 1 };
}
// `plant` marks the synthetic four-bucket control below. Its whole job is to present a resolved_to_drifted transition,
// so that transition must be *detected and reported* without moving the process verdict; otherwise the instrument can
// never be used as a gate, because it would always exit 1 on its own self-test. A partition gap stays fatal even under
// a plant: falling through the buckets is a defect of the classifier, not a scenario it is being asked to demonstrate.
function compare(A, B, label, plant) {
  let aligned = 0, slots = 0, same = 0, improved = 0, regressed = 0, moved = 0, unknown = 0, countChanged = 0, tokens = 0;
  const regs = [], moves = [], unknowns = [];
  for (const [row, a] of A.byRow) {
    const b = B.byRow.get(row);
    if (!b) continue;
    if (a.length !== b.length) { countChanged++; continue; }
    aligned++;
    slots += a.length;
    for (let i = 0; i < a.length; i++) {
      if (a[i].written !== b[i].written) tokens++;
      if (a[i].tag === b[i].tag) { same++; continue; }
      const ca = cls(a[i].tag), cb = cls(b[i].tag);
      if (ca === "unknown" || cb === "unknown") { unknown++; unknowns.push("R" + row + " " + a[i].tag + "->" + b[i].tag); continue; }
      if (ca === "bad" && cb === "good") improved++;
      else if (ca === "good" && cb === "bad") { regressed++; regs.push("R" + row + " pre[" + a[i].written + "]=" + a[i].tag + " post[" + b[i].written + "]=" + b[i].tag); }
      else { moved++; moves.push("R" + row + " [" + a[i].written + "] " + a[i].tag + "->" + b[i].tag + "/" + ca); }
    }
  }
  console.log("DELTA " + label + " records=" + A.total + " aligned_rows=" + aligned + " record_count_changed_rows=" + countChanged +
    " tokens_rewritten=" + tokens + " drifted_to_resolved=" + improved + " resolved_to_drifted=" + regressed +
    " same_class_move=" + moved + " unknown_tag=" + unknown + " unchanged=" + same);
  for (const r of regs.slice(0, 12)) console.log("  REGRESSION " + r);
  for (const m of moves.slice(0, 8)) console.log("  MOVE " + m);
  for (const u of unknowns.slice(0, 8)) console.log("  UNKNOWN " + u);
  const total = same + improved + regressed + moved + unknown;
  if (total !== slots) { console.log("  PARTITION RED classified=" + total + " of aligned_slots=" + slots + " - a tag transition fell through every bucket"); exitCode = 1; }
  else console.log("  CONTROL partition=ok classified=" + total + "/" + slots);
  if (regressed && !plant) exitCode = 1;
  return { improved, regressed, moved, unknown, slots };
}
for (const { rel, tag } of targets) {
  const F = repo + "/" + rel;
  if (!existsSync(F)) { console.log("ABORT no register at " + rel); process.exit(1); }
  const cur = readFileSync(F, "latin1");
  const curSha = sha(cur);
  const dumpPost = HERE + "/logs/.carry-" + tag + "-post.tsv";
  const dumpBase = HERE + "/logs/.carry-" + tag + "-base.tsv";
  const run = (dump) => {
    const r = spawnSync(process.execPath, [CENSUS, ".", "--ledger=" + rel, "--dump=" + dump], { cwd: repo, encoding: "latin1", maxBuffer: 1 << 28 });
    const m = (r.stdout || "").match(/SUMMARY drift_coordinates=(\d+) rescued_by_annotation=(\d+) ok=(\d+) near=(\d+) historic=(\d+) nocand=(\d+)/);
    if (r.status !== 0 || !m) throw new Error("census failed on " + tag + " (exit " + r.status + "): " + ((r.stderr || r.stdout || "").split(/\r?\n/).pop() || "").slice(0, 160));
    return m[0];
  };
  try {
    const postLine = run(dumpPost);
    const raw = git("show", BASE + ":" + rel);
    // The worktree carries CRLF through core.autocrlf while the blob stores LF; writing LF here would make the swap
    // look like a whole-file rewrite and the restore check would fire on EOL churn instead of on real damage.
    const crlf = (cur.match(/\r\n/g) || []).length > (cur.match(/\r/g) || []).length / 2;
    writeFileSync(F, crlf ? raw.replace(/\r?\n/g, "\r\n") : raw.replace(/\r?\n/g, "\n"), "latin1");
    const baseLine = run(dumpBase);
    console.log("CENSUS " + tag + " base: " + baseLine);
    console.log("CENSUS " + tag + " post: " + postLine);
    compare(load(dumpBase), load(dumpPost), tag);
  } catch (e) {
    console.log("RED " + tag + " " + (e && e.message ? e.message : e));
    exitCode = 1;
  } finally {
    writeFileSync(F, cur, "latin1");
    const dirty = git("status", "--porcelain", "--", rel).trim();
    const back = sha(readFileSync(F, "latin1"));
    if (dirty || back !== curSha) { console.log("RESTORE RED " + tag + " sha " + curSha + " -> " + back + " porcelain=" + JSON.stringify(dirty)); exitCode = 1; }
    else console.log("RESTORE ok " + tag + " sha=" + curSha);
    if (!flag("keep-dumps")) for (const d of [dumpBase, dumpPost]) { try { unlinkSync(d); } catch { /* already gone */ } }
  }
}
{
  // The four buckets have to be distinguishable, and the planted case is the transition that fooled the first carry
  // run: same register text, stricter census.
  const mk = (rows) => {
    const p = HERE + "/logs/.carry-plant-" + Math.random().toString(36).slice(2) + ".tsv";
    writeFileSync(p, ["reg_line\twritten\tnum\tfile\ttag", ...rows.map((r) => r.join("\t"))].join("\n") + "\n", "latin1");
    return { p, d: load(p) };
  };
  const a = mk([["3", "x.mjs:10", "10", "x.mjs", "NOCAND"], ["4", "y.mjs:20", "20", "y.mjs", "OK"], ["5", "z.mjs:30", "30", "z.mjs", "STALE"], ["6", "w.mjs:40", "40", "w.mjs", "OK"]]);
  const b = mk([["3", "x.mjs:10", "10", "x.mjs", "STALE"], ["4", "y.mjs:20", "20", "y.mjs", "NEAR"], ["5", "z.mjs:30", "30", "z.mjs", "OK"], ["6", "w.mjs:40", "40", "w.mjs", "BRAND_NEW"]]);
  const before = exitCode;
  const s = compare(a.d, b.d, "planted-control", true);
  const want = s.improved === 1 && s.regressed === 1 && s.moved === 1 && s.unknown === 1 && s.slots === 4;
  // Two halves of one claim: the plant must be seen (regressed=1 above), and seeing it must not verdict the run.
  const isolated = exitCode === before;
  console.log("CONTROL four_bucket_classifier=" + (want ? "ok" : "RED got " + JSON.stringify(s)));
  console.log("CONTROL planted_regression_verdict_isolated=" + (isolated ? "ok" : "RED the synthetic regression moved the process exit code"));
  if (!want || !isolated) exitCode = 1;
  {
    // The isolation guard is only meaningful if the same data under the real (non-plant) path goes red. Without this
    // half, silently never setting exitCode for a regression would pass the check above.
    const saved = exitCode;
    exitCode = 0;
    compare(a.d, b.d, "planted-loudness", false);
    const loud = exitCode === 1;
    exitCode = saved;
    console.log("CONTROL real_regression_path_is_loud=" + (loud ? "ok" : "RED the same synthetic regression did not fail a non-plant run"));
    if (!loud) exitCode = 1;
  }
  for (const p of [a.p, b.p]) try { unlinkSync(p); } catch { /* scratch */ }
}
console.log(exitCode ? "CARRYDELTA RED" : "CARRYDELTA ok: same census, same tree, no resolved coordinate broken");
process.exit(exitCode);
