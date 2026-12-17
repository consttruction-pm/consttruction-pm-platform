// Does the live-DSN python evidence carry across merge 8?
//
// The python witnesses are the most expensive leg on this host (leg A 877 s, leg B 851 s), so the question is asked of
// the inputs rather than answered by habit: a leg can carry only if (a) the trees it compiles and imports are
// byte-identical across the merge, and (b) none of its files opens a path the merge changed. (a) is a git tree
// comparison, (b) is the same token scan the chunk-carry instrument uses, pointed at the named files instead of the
// chunk lists. Anything that fails either test is named and has to run again; a clean answer is printed as a verdict
// the matrix row can quote, and a planted path proves the scan can go red.
//
// usage: node tools005-python-carry-merge8.mjs [--plant <path>]
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const PRE = "de9f81e53"; // branch head before merge 8
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const paths = (a) => git(a).split(/\r?\n/).filter(Boolean);

// The files the live-DSN leg runs (gates/tools005-merge5-python.txt FILES=) plus the two migrations families the
// merge-7 leg ran beside them.
const LIVE_LEG_FILES = [
  "tests/test_migrations_summary_register.py",
  "tests/test_migrations_summarize_store.py",
  "tests/test_migrations_identity_account_columns.py",
  "tests/test_migrations_tracking_registers.py",
  "tests/test_summarize_postgres.py",
  "tests/test_postgres_administration_store.py",
  "tests/test_admin_general_options_v26.py",
  "tests/test_summarize_periods_v26.py",
  "tests/test_bid_comparison.py",
  "tests/test_bid_comparison_policy.py",
  "tests/test_ai_action_bid_tools.py",
  "tests/architecture/test_ai_action_tool_contracts.py",
];

const MERGE = git(["rev-list", "--merges", "-n", "1", "HEAD"]).trim();
const PRE_PARENT = git(["rev-list", "--parents", "-n", "1", MERGE]).trim().split(/\s+/)[1];
if (!PRE_PARENT) throw new Error("cannot read the first parent of the newest merge");
if (PRE_PARENT.slice(0, 9) !== PRE) throw new Error(`the newest merge's first parent is ${PRE_PARENT.slice(0, 9)} but this instrument is pinned to ${PRE}`);
// Same trap the chunk scanner documents: after the merge, origin/main is an ancestor of HEAD, so
// merge-base(HEAD, origin/main) is main's tip and the delta is empty.
const MB = git(["merge-base", PRE_PARENT, "origin/main"]);
const changed = paths(["diff", "--name-only", MB, "origin/main"]);
if (!changed.length) throw new Error(`main's delta against ${MB.slice(0, 9)} is empty — the carry question does not arise, or the base came from the wrong side of the merge`);
const plants = process.argv.slice(2).filter((a) => !a.startsWith("--"));
for (const p of plants) if (!changed.includes(p)) changed.push(p);
const basenames = new Set(changed.map((p) => p.split("/").pop()));
const prefixes = new Set();
for (const p of changed) {
  const parts = p.split("/");
  for (let i = 2; i < parts.length; i++) prefixes.add(parts.slice(0, i).join("/"));
}

const trees = {};
for (const d of ["src", "tests", "apps", "docs/qa"]) {
  const a = git(["rev-parse", `${PRE}:${d}`]);
  const b = git(["rev-parse", `HEAD:${d}`]);
  trees[d] = { before: a, after: b, identical: a === b };
}

const hits = {};
for (const f of LIVE_LEG_FILES) {
  let text = "";
  try { text = git(["show", `HEAD:${f}`]); } catch { hits[f] = ["file missing at HEAD"]; continue; }
  const named = [];
  if (changed.includes(f)) named.push("changed itself");
  for (const p of changed) if (text.includes(p) && !named.includes(p)) named.push(p);
  for (const b of basenames) if (b.endsWith(".py") && text.includes(b) && !named.includes(b)) named.push(b);
  for (const d of prefixes) {
    if ((d.startsWith("apps/") || d.startsWith("docs/")) && text.includes('"' + d)) named.push(d);
  }
  if (named.length) hits[f] = named;
}

console.log(`merge_head=${git(["rev-parse", "--short", "HEAD"])} pre_merge=${PRE} merge_base=${MB.slice(0, 9)} main_tip=${git(["rev-parse", "--short", "origin/main"])} changed_paths=${changed.length}${plants.length ? ` planted=${plants.length}` : ""}`);
for (const [d, t] of Object.entries(trees)) {
  console.log(`  tree ${d}: ${t.before.slice(0, 12)} -> ${t.after.slice(0, 12)} identical=${t.identical}`);
}
console.log(`live_leg_files=${LIVE_LEG_FILES.length} carriers=${Object.keys(hits).length}`);
for (const [f, n] of Object.entries(hits)) console.log(`  ${f} :: ${n.slice(0, 4).join(", ")}${n.length > 4 ? ` (+${n.length - 4})` : ""}`);
const pythonStable = trees.src.identical && trees.tests.identical;
const verdict = !pythonStable || Object.keys(hits).length ? "RE_RUN" : "CARRY_OK";
console.log(`python_inputs_identical=${pythonStable} names_a_changed_path=${Object.keys(hits).length > 0}`);
console.log(`PYTHON_CARRY_VERDICT=${verdict}`);
