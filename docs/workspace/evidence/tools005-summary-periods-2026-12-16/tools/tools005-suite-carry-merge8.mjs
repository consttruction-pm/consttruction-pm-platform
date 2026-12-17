// Static merge-8 suite-carry measurement: which python test files can even see what main changed.
//
// The suite number is the expensive quantity (73 minutes of the host's single writable line), so before re-running it
// this instrument asks the question the chunk-level carry rule demands: the suites inputs are `src`, `tests`, and the
// repository files a test *opens*. Main's delta since the merge base is 51 paths under `apps/` and `docs/` only, so a
// chunk can be carried unchanged unless one of its files names a changed path, a changed basename, or a directory a
// changed path lives in. Everything else is a claim about a file the python suite never reads.
//
// Run: node e2e-tmp/measure-merge8-carry.mjs
import { execFileSync } from "node:child_process";
import { readFileSync, existsSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" });
// The delta must be measured from the branch side of the merge. After merge 8, origin/main is an ancestor of HEAD,
// so merge-base(HEAD, origin/main) is main's own tip and the diff comes out empty — an instrument that then reports
// "nothing can see what main changed" is vacuous, not clean. The branch's pre-merge head is the merge's first parent,
// and its merge-base with main is the commit both sides started from.
const MERGE = git(["rev-list", "--merges", "-n", "1", "HEAD"]).trim();
const PRE = git(["rev-list", "--parents", "-n", "1", MERGE]).trim().split(/\s+/)[1];
if (!PRE) throw new Error("cannot read the first parent of the newest merge");
const MB = git(["merge-base", PRE, "origin/main"]).trim();
const mainTip = git(["rev-parse", "origin/main"]).trim();

const changed = git(["diff", "--name-only", MB, mainTip]).replace(/\r/g, "").split("\n").filter(Boolean);
if (!changed.length) throw new Error(`main's delta against ${MB.slice(0, 9)} is empty — either main has not moved, and then no carry question arises, or the base was computed from the wrong side of the merge`);
// Negative control: a "changed" path nobody reads can make this instrument report a clean carry vacuously, so the
// same binary accepts planted paths and must widen the affected set. Run with e.g.
//   node tools/tools005-suite-carry-merge8.mjs src/construction_pm/deployment/migrations.py
const plants = process.argv.slice(2).filter((a) => !a.startsWith("--"));
for (const p of plants) if (!changed.includes(p)) changed.push(p);
if (plants.length) console.log(`planted_paths=${plants.length} (${plants.join(", ")})`);
const changedSet = new Set(changed);
const basenames = new Set(changed.map((p) => p.split("/").pop()));
// A changed path's ancestors are the strings a test actually writes: nothing opens "apps/web/src/main.ts" while a
// fixture holds "apps/web/src", so the directory prefixes are part of the match set.
const prefixes = new Set();
for (const p of changed) {
  const parts = p.split("/");
  for (let i = 2; i < parts.length; i++) prefixes.add(parts.slice(0, i).join("/"));
}

const chunkFiles = {};
let total = 0;
for (let i = 0; i < 23; i++) {
  const name = `chunk-${String(i).padStart(2, "0")}`;
  const list = `${ROOT}/${BUNDLE}/suite/lists/${name}`;
  if (!existsSync(list)) throw new Error(`missing ${name} list`);
  chunkFiles[name] = readFileSync(list, "utf8").replace(/\r/g, "").split("\n").filter(Boolean);
  total += chunkFiles[name].length;
}

const hits = new Map();
const addHit = (file, chunk, token) => {
  if (!hits.has(file)) hits.set(file, { chunks: new Set(), tokens: new Set() });
  const h = hits.get(file);
  if (chunk) h.chunks.add(chunk);
  h.tokens.add(token);
};

// 1. the test files themselves, read at HEAD (not the working tree, so an unstaged edit cannot flatter the answer)
const filesAtHead = new Set();
for (const [chunk, list] of Object.entries(chunkFiles)) for (const f of list) filesAtHead.add(f);
const pyFiles = [...filesAtHead].filter((f) => f.endsWith(".py"));
if (pyFiles.length !== filesAtHead.size) {
  console.log(`note: ${filesAtHead.size - pyFiles.length} non-python entries in the chunk lists (checked separately below)`);
}
const readHead = (f) => {
  try { return git(["show", `HEAD:${f}`]); } catch { return null; }
};
const nonPy = [...filesAtHead].filter((f) => !f.endsWith(".py"));
for (const f of nonPy) { if (changedSet.has(f)) addHit(f, null, "changed itself"); }

for (const f of pyFiles) {
  if (changedSet.has(f)) { addHit(f, null, "changed itself"); continue; }
  const text = readHead(f);
  if (text === null) { addHit(f, null, "listed but not in HEAD"); continue; }
  for (const p of changed) if (text.includes(p)) addHit(f, null, p);
  for (const b of basenames) if (b.endsWith(".py") && text.includes(b)) addHit(f, null, b);
  // Quoted directory constants are how a fixture points at a tree it walks; matching the quote keeps a prose
  // mention of "apps/web" from being read as a dependency.
  for (const d of prefixes) if ((d.startsWith("apps/") || d.startsWith("docs/")) && text.includes(`"${d}`)) addHit(f, null, d);
}

// 2. conftest.py files: a shared fixture is read by every chunk that collects under its directory
const conftests = git(["ls-files", "tests"]).replace(/\r/g, "").split("\n").filter((f) => f.endsWith("conftest.py"));
const conftestHits = [];
for (const c of conftests) {
  const text = readHead(c) || "";
  const named = changed.filter((p) => text.includes(p));
  const dirs = [...prefixes].filter((d) => (d.startsWith("apps/") || d.startsWith("docs/")) && text.includes('"' + d));
  if (named.length || dirs.length) conftestHits.push({ conftest: c, named: named.concat(dirs) });
}

// 3. map the carriers back to chunks
const byChunk = {};
for (const [f, h] of hits) {
  for (const [chunk, list] of Object.entries(chunkFiles)) if (list.includes(f)) (byChunk[chunk] ||= []).push(f);
}
const affected = Object.keys(byChunk).sort();
const carried = Object.keys(chunkFiles).filter((c) => !byChunk[c]);

const byTop = changed.reduce((a, p) => ((a[p.split("/")[0]] = (a[p.split("/")[0]] || 0) + 1), a), {});
console.log(`merge_base=${MB.slice(0, 9)} main_tip=${mainTip.slice(0, 9)} changed_paths=${changed.length} by_top_dir=${Object.entries(byTop).map(([k, v]) => `${k}=${v}`).join(" ")}`);
console.log(`chunk_files_total=${total} unique=${filesAtHead.size} python=${pyFiles.length}`);
console.log(`mechanism_carriers=${hits.size}`);
for (const [f, h] of [...hits].sort()) console.log(`  ${f} :: ${[...h.tokens].slice(0, 4).join(", ")}${h.tokens.size > 4 ? ` (+${h.tokens.size - 4})` : ""}`);
console.log(`conftest_carriers=${conftestHits.length}`);
for (const c of conftestHits) console.log(`  ${c.conftest} :: ${c.named.slice(0, 3).join(", ")}`);
console.log(`affected_chunks=${affected.length} [${affected.join(", ")}]`);
console.log(`carried_chunks=${carried.length} [${carried.join(", ")}]`);
const affectedFiles = affected.reduce((a, c) => a + chunkFiles[c].length, 0);
console.log(`affected_chunk_files=${affectedFiles} carried_chunk_files=${total - affectedFiles}`);
if (!affected.length) console.log("SUITE_CARRY=ALL_CHUNKS src/tests unchanged and no python file names a changed path");
