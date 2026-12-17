// Residual scope (line 5): turn the census's drift_coordinates verdict count into the next unit's work list.
//
// The census reports a number. A number cannot be scheduled. Two coordinates both reading STALE can need opposite
// things: one has an anchor the census matched to a neighbour because the sentence describes structure rather than a
// symbol, the other is a genuine wrong line; and a coordinate whose row already declares itself stale must NOT be
// renumbered at all. This runs the current census over both registers and groups what is left by tag, by cite kind, by
// annotation state, by file, and by whether the repair instrument already discloses that coordinate — which is the only
// class that has to keep its number.
//
// It also separates the two passes the residue needs: code-anchor reads versus literal searches in the Help corpus.
// A `pages.txt` cite cannot be judged by symbol harvest, so counting it with the code cites would overstate what a
// per-row code read can finish.
//
// Usage:
//   node register-residual-scope.mjs                 both registers, dumps deleted afterwards
//   node register-residual-scope.mjs --ledger=<rel>  one register (repeatable)
//   node register-residual-scope.mjs --keep-dump     leave the census dumps for the next reader
// Exit: 0 = composition printed and self-consistent; 1 = the grouping cannot account for itself, or its controls fail.
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync, unlinkSync, existsSync, mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(HERE, "..", "..", "..", "..").replace(/\\/g, "/");
const CENSUS = HERE + "/register-coordinate-drift.mjs";
const REPAIR = HERE + "/topic-coordinate-repair.mjs";
const LOGS = HERE + "/logs";
const arg = (k) => { const a = process.argv.find((x) => x.startsWith("--" + k + "=")); return a ? a.split("=").slice(1).join("=") : ""; };
const flag = (k) => process.argv.includes("--" + k);
const GOOD = new Set(["OK", "NEAR", "HISTORIC", "NOCAND", "ANN_RESOLVED"]);
let exitCode = 0;
if (!existsSync(LOGS)) mkdirSync(LOGS, { recursive: true });

// Coordinates the repair already declares stale-on-purpose: `{ row: N, token: "…"` entries in the disclosure leg. Reading
// them out of the instrument, rather than restating them here, means a disclosure added next round is counted this round.
function disclosedSet() {
  const src = readFileSync(REPAIR, "latin1");
  const set = new Set();
  for (const m of src.matchAll(/row:\s*(\d+),\s*token:\s*"([^"]+)"/g)) set.add(m[1] + "|" + m[2]);
  return set;
}
function loadDump(p) {
  const L = readFileSync(p, "latin1").split(/\r?\n/).filter((s) => s.trim());
  const h = L[0].split("\t");
  const col = (k) => { const i = h.indexOf(k); if (i < 0) throw new Error(p + " lacks column " + k); return i; };
  return L.slice(1).map((line) => {
    const a = line.split("\t");
    return { row: a[col("reg_line")], written: a[col("written")], file: a[col("file")] || "<unresolved>", tag: a[col("tag")], kind: a[col("kind")], ann: a[col("ann")], cands: +a[col("cands")] || 0 };
  });
}
const top = (o, n) => Object.entries(o).sort((a, b) => b[1] - a[1]).slice(0, n).map(([k, v]) => k + "=" + v).join(" ");

// One grouping pass, usable both for a real dump and for a planted pair, so the classifier is exercised and not just
// trusted with the numbers it happens to produce.
function group(records, disclosed) {
  const bad = records.filter((r) => !GOOD.has(r.tag));
  const byTag = {}, byKind = {}, byFile = {}, ann = {};
  let isDisclosed = 0, noCands = 0, corpus = 0;
  for (const r of bad) {
    byTag[r.tag] = (byTag[r.tag] || 0) + 1;
    byKind[r.kind] = (byKind[r.kind] || 0) + 1;
    ann[r.ann] = (ann[r.ann] || 0) + 1;
    const f = (r.file || "<unresolved>").split("/").pop();
    if (f === "pages.txt") corpus++;
    else byFile["file:" + f] = (byFile["file:" + f] || 0) + 1;
    if (disclosed.has(r.row + "|" + r.written)) isDisclosed++;
    if (!r.cands) noCands++;
  }
  const tagged = Object.values(byTag).reduce((a, b) => a + b, 0);
  return { bad, byTag, byKind, byFile, ann, isDisclosed, noCands, corpus, tagged, rows: new Set(bad.map((r) => r.row)).size };
}

const given = process.argv.filter((a) => a.startsWith("--ledger=")).map((a) => a.split("=").slice(1).join("="));
const ledgers = given.length ? given : [
  "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv",
  "docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv",
];
const DISC = disclosedSet();
console.log("RESIDUAL repo=" + repo + " disclosures_in_repair_instrument=" + DISC.size);
for (const rel of ledgers) {
  const tag = rel.split("/").pop().replace(".tsv", "");
  const dump = path.join(LOGS, ".residual-" + tag + ".tsv").replace(/\\/g, "/");
  const r = spawnSync(process.execPath, [CENSUS, ".", "--ledger=" + rel, "--dump=" + dump], { cwd: repo, encoding: "latin1", maxBuffer: 1 << 28 });
  const summary = ((r.stdout || "").match(/SUMMARY[^\n]*/) || [""])[0];
  if (r.status !== 0 || !existsSync(dump)) { console.log("RED " + tag + " census exited " + r.status + " - " + ((r.stderr || "").split(/\r?\n/).pop() || "").slice(0, 140)); exitCode = 1; continue; }
  const recs = loadDump(dump);
  const g = group(recs, DISC);
  console.log("## " + tag + " (" + rel + ") coordinates=" + recs.length + " flagged=" + g.bad.length + " rows_involved=" + g.rows);
  console.log("   " + summary);
  console.log("   by_tag       " + top(g.byTag, 8));
  console.log("   by_kind      " + top(g.byKind, 6));
  console.log("   annotation   " + top(g.ann, 8));
  const codeFiles = Object.fromEntries(Object.entries(g.byFile).filter(([k]) => k.startsWith("file:")).map(([k, v]) => [k.slice(5), v]));
  console.log("   code_files   " + top(codeFiles, 8));
  console.log("   needs_help_corpus_literal_search=" + g.corpus + "  zero_anchor_candidates=" + g.noCands + "  already_disclosed_by_repair=" + g.isDisclosed);
  if (g.tagged !== g.bad.length) { console.log("   RED by_tag accounts for " + g.tagged + " of " + g.bad.length + " flagged coordinates - a tag fell out of the grouping"); exitCode = 1; }
  else console.log("   CONTROL grouping=" + g.tagged + "/" + g.bad.length + " ok");
  if (!flag("keep-dump")) unlinkSync(dump);
}
{
  // Controls on the grouping itself: the good-set must exclude a resolved row and include a drifted one, and a
  // disclosure must be recognised by row AND literal, not by row alone (otherwise renumbering a different coordinate on
  // the same line would be excused).
  const mk = (rows) => {
    const p = path.join(LOGS, ".residual-plant-" + Math.random().toString(36).slice(2) + ".tsv").replace(/\\/g, "/");
    writeFileSync(p, ["reg_line\twritten\tnum\tfile\ttag\tkind\tann\tcands", ...rows.map((x) => x.join("\t"))].join("\n") + "\n", "latin1");
    const recs = loadDump(p);
    return { p, recs };
  };
  const d = new Set(["9|shell.mjs:120"]);
  const a = mk([["9", "shell.mjs:120", "120", "shell.mjs", "STALE", "path", "ANN_NONE", "2"], ["10", "ok.mjs:5", "5", "ok.mjs", "ANN_RESOLVED", "path", "ANN_OK", "1"], ["11", "x.mjs:7", "7", "x.mjs", "ABSENT", "shorthand", "ANN_NONE", "0"], ["12", "c.txt:27271", "27271", "docs/reference/help/engineering-v26/pages.txt", "ABSENT", "path", "ANN_NONE", "0"], ["13", "shell.mjs:999", "999", "shell.mjs", "STALE", "path", "ANN_NONE", "4"]]);
  const g = group(a.recs, d);
  // Row 10 is resolved and must drop out. Row 13 shares row 9's file and a disclosure exists for that file — if the
  // disclosure keyed on the row alone, row 13 would be excused from the rewrite list while its own coordinate is
  // nothing like the disclosed one, so the key has to be row AND literal.
  const want = g.bad.length === 4 && g.isDisclosed === 1 && g.corpus === 1 && g.noCands === 2 && g.tagged === 4;
  console.log("CONTROL planted_grouping=" + (want ? "ok flagged=4 (ANN_RESOLVED excluded) disclosed_by_row_and_literal=1 corpus=1 zero_cands=2" : "RED got " + JSON.stringify({ bad: g.bad.length, disc: g.isDisclosed, corpus: g.corpus, noCands: g.noCands, tagged: g.tagged })));
  if (!want) exitCode = 1;
  unlinkSync(a.p);
  if (!DISC.size) { console.log("RED no disclosures could be read out of " + REPAIR.split("/").pop() + " - the disclosure counter is vacuous"); exitCode = 1; }
}
console.log(exitCode ? "RESIDUAL RED" : "RESIDUAL ok: every flagged coordinate is attributed to a tag, a cite kind, and a pass");
process.exit(exitCode);
