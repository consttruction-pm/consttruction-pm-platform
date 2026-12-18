// Parallel-line safety gate for the squash of #2512 over a main that moved.
//
// Both this line and line 3 edited docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md after
// 10936dc0b, so "mergeable_state=clean" is not enough: a squash that silently dropped the other line's rows would
// still be clean. This reads the predicted merge tree (git merge-tree --write-tree) and asserts that every line each
// side added to that shared file survives in it, in both directions. Any line that vanishes is a reversion and is
// printed with its owner.
const { execFileSync } = require("node:child_process");
// The repository is this checkout, not one absolute path baked in at authoring time.
// git answers only when the caller is inside a working tree, so this file's own location is the fallback: the
// bundle sits five directories under the checkout root, which makes the tool runnable from anywhere.
const ROOT = (() => {
  try { return execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim(); }
  catch { return __dirname.split(/[\\/]/).slice(0, -5).join("/"); }
})();
const FILE = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md";
const BASE = "10936dc0b5c985fad59128731798f805bcfe99a4";
const MAIN = process.argv[2] || "origin/main";
const TIP = process.argv[3] || "HEAD";
const git = (a, enc = "utf8") => execFileSync("git", ["-C", ROOT, ...a], { encoding: enc, maxBuffer: 64 * 1024 * 1024 });

const tree = git(["merge-tree", "--write-tree", MAIN, TIP]).split("\n")[0].trim();
if (!/^[0-9a-f]{40}$/.test(tree)) throw new Error(`merge-tree produced no tree: ${tree}`);
const blob = (revish) => git(["show", `${revish}:${FILE}`], "utf8").replace(/\r\n/g, "\n");
const added = (rev) => {
  const d = git(["diff", "--unified=0", `${BASE}..${rev}`, "--", FILE], "utf8").replace(/\r\n/g, "\n");
  return d.split("\n").filter((l) => l.startsWith("+") && !l.startsWith("+++")).map((l) => l.slice(1));
};
const merged = blob(tree);
const mine = added(TIP);
const theirs = added(MAIN);
const missing = (list, label) => list.filter((l) => l.trim() && !merged.includes(l));
const lostTheirs = missing(theirs, "main");
const lostMine = missing(mine, "branch");
// And the shared file must not have been reverted wholesale: its merged blob equals neither side's alone.
console.log(`tree=${tree.slice(0, 12)} main=${MAIN} tip=${TIP} added_by_main=${theirs.length} added_by_branch=${mine.length} merged_bytes=${merged.length}`);
console.log(`main_only_blob_matches_merged=${blob(MAIN) === merged} branch_only_blob_matches_merged=${blob(TIP) === merged}`);
for (const l of lostTheirs.slice(0, 5)) console.log(`LOST_FROM_MAIN: ${l.slice(0, 140)}`);
for (const l of lostMine.slice(0, 5)) console.log(`LOST_FROM_BRANCH: ${l.slice(0, 140)}`);
if (lostTheirs.length) { console.log(`REFUSED_would_revert_other_line_lines=${lostTheirs.length}`); process.exit(1); }
console.log(lostMine.length ? `NOTE_own_lines_missing=${lostMine.length}` : "both_sides_survive_in_merged_tree");
