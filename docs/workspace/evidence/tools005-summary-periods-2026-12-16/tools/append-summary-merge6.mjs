// Appends the merge-6 section: the one main move under this branch that had nothing to resolve, and what that
// permits. The section exists because "the merge was clean" is a claim about objects, and the objects are what the
// checks leg reads — predicted tree against produced tree, code sub-trees against the pre-merge head, the built
// bundle against the merge-5 gate build, and the carry instrument over the suite head.
//
// Run: node docs/workspace/evidence/tools005-summary-periods-2026-12-16/tools/append-summary-merge6.mjs [--dry]
import { appendFileSync, existsSync, readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const SUMMARY = `${ROOT}/${BUNDLE}/summary.md`;
const DRY = process.argv.includes("--dry");
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const short = (s) => s.slice(0, 9);
const need = (rel) => {
  const p = `${ROOT}/${BUNDLE}/${rel}`;
  if (!existsSync(p)) throw new Error(`missing ${rel} — merge 6 has not been measured yet`);
  return readFileSync(p, "utf8").replace(/\r/g, "");
};
const f = (src, re, label, grp = 1) => {
  const m = src.match(re);
  if (!m) throw new Error(`${label} not readable (${re})`);
  return grp === 0 ? m[0] : m[grp];
};

const chk = need("gates/tools005-merge6-checks.txt");
const carry = need("gates/tools005-merge6-carry.txt");
const head = git(["rev-parse", "HEAD"]);
if (!/^bound_head=/m.test(chk)) throw new Error("the merge-6 checks leg is not bound — run tools005-merge3-bind.mjs on it");
// The leg binds to the merge commit, so HEAD is allowed to sit above it — but only with the trees this unit's gates
// measure still identical to the merge's. A moved src or tests tree would mean the leg measured a different
// deployment than the one that lands, and no amount of prose fixes that.
const boundHead = f(chk, /head=(\w{40})/, "bound head");
if (git(["merge-base", "--is-ancestor", boundHead, head]) !== "") {
  throw new Error(`the leg's bound head ${short(boundHead)} is not an ancestor of HEAD ${short(head)} — the leg does not describe this branch`);
}
const mergeCommit = f(chk, /merge6_commit=(\w{7,9})/, "merge commit");
const mergeLine = f(chk, /merge6_commit=([^\n]+)/, "merge6_commit", 0);
for (const d of ["src", "tests"]) {
  if (git(["rev-parse", `${boundHead}:${d}`]) !== git(["rev-parse", `${head}:${d}`])) {
    throw new Error(`${d} differs between the leg's bound head ${short(boundHead)} and HEAD ${short(head)} — re-run the leg`);
  }
}
const headDelta = f(chk, /head_over_merge6=([^\n]*)/, "head delta over the merge").trim();
const predTree = f(chk, /predicted_tree=(\w{40}) predicted_conflicted_paths=(\d+)/, "predicted_tree");
const predConf = Number(f(chk, /predicted_tree=\w{40} predicted_conflicted_paths=(\d+)/, "predicted_conflicted_paths"));
const actualTree = f(chk, /actual_tree=(\w{40})/, "actual_tree");
const treeEq = f(chk, /tree_equality=(\w+)/, "tree_equality");
if (treeEq !== "yes") throw new Error(`tree_equality=${treeEq}: the produced merge is not the predicted one`);
if (predTree !== actualTree) throw new Error(`predicted ${short(predTree)} != actual ${short(actualTree)} despite tree_equality=yes`);
if (predConf !== 0) throw new Error(`the prediction says ${predConf} conflicted paths, so this merge was not clean`);
const mainPaths = Number(f(chk, /main_paths=(\d+)/, "main_paths"));
const codePaths = Number(f(chk, /code_paths_touched=(\d+)/, "code_paths_touched"));
if (codePaths !== 0) throw new Error(`main touched ${codePaths} code paths — the "docs only" framing is wrong`);
const stat = f(chk, /added=(\d+) deleted=(\d+)/, "main diffstat", 0);
const markers = Number(f(chk, /markers_in_tracked_files=(\d+)/, "markers"));
if (markers !== 0) throw new Error(`${markers} tracked files carry conflict markers`);
const trees = [...chk.matchAll(/ {2}(\S+) tree (IDENTICAL|CHANGED)/g)].map((m) => `${m[1]}=${m[2].toLowerCase()}`).join(" ");
const steps = Number(f(chk, /steps=(\d+) contiguous=(\w+)/, "steps"));
if (f(chk, /steps=\d+ contiguous=(\w+)/, "contiguous") !== "True") throw new Error("registry not contiguous after the merge");
const tail = f(chk, /tail=([^\n]+)/, "registry tail");
const sameDisk = f(chk, /same_as_disk=(\w+)/, "bundle identity");
const diskDigest = f(chk, /disk_bundle_sha256=(\w{64})/, "disk bundle");
const carryLine = f(carry, /paths=\d+ blocking=\d+ code_same=\w+ client_identical=\w+ verdict=\w+/, "carry summary", 0);
const verdict = f(carry, /verdict=(\w+)/, "carry verdict");
const diffList = f(chk, /diff_vs_pre_merge=([^\n]+)/, "diff vs pre-merge");

const BLOCK = `

## Merge 6: a clean main move, and what a clean merge is allowed to inherit

Main moved once more while merge 5's legs ran: \`${f(chk, /merged_main=(\\w{7,9})/, "merged main")}\` changes a single
file, \`docs/deploy/PRODUCTION_VERCEL.md\`, \`${stat}\`, and no \`src\`, \`tests\` or \`apps\` path
(\`code_paths_touched=${codePaths}\`). It was taken as \`git merge\` produced it — \`${mergeLine}\` — because the ownership
boundary says line 1's Enterprise units merge another line's deploy document rather than edit it.

This merge is measured from objects, not described. \`git merge-tree --write-tree 429a8dcd6 59a3d1a29\` made the
prediction before the merge existed, and the merge matched it exactly: \`predicted_tree=${predTree.slice(0, 12)}…\` and
\`actual_tree=${actualTree.slice(0, 12)}…\` are the same OID, \`predicted_conflicted_paths=${predConf}\`,
\`markers_in_tracked_files=${markers}\`. Where a merge needs hand-written resolution the produced tree differs from the
prediction by construction (merge 5 above); where it does not, tree equality is the proof that nothing was
hand-resolved. The changed file list against the pre-merge head is \`${diffList.trim() || "empty"}\`, and the code
sub-trees come through untouched: ${trees}. The registry still reads \`steps=${steps} contiguous=True\`
(\`tail=${tail}\`), and \`apps/web/dist\` still hashes \`${diskDigest.slice(0, 8)}…\` — \`same_as_disk=${sameDisk}\` against
the merge-5 build leg.

That is why the remaining legs run once on this tree instead of being re-measured per main move.
\`tools/tools005-carry-proof.mjs\` over \`372080f4f\` → \`${mergeCommit}\` says

\`\`\`
${carryLine}
\`\`\`

\`verdict=${verdict}\`. Merge 5's refusal was a code merge moving the ground under a suite number; merge 6 moves one
deploy document. The distinction is the instrument's, not this paragraph's: the same script, the same inputs, the
opposite verdict, because \`src\` and \`tests\` and the client contract are byte-identical here. The verdict is stated
against the merge commit rather than against a moving HEAD, and the only thing above it on this branch is
\`${headDelta || "nothing"}\` — the live-leg repairs merge 5 exposed, which are re-measured deliberately and not
carried. Witness run 09, the merge-5 and merge-6 checks, and the full partitioned suite are measured on
\`${short(head)}\`, and \`src\` and \`tests\` hash identically between it and the leg's bound head \`${short(boundHead)}\`
(measured in this script, not asserted), so no leg on this line is stamped with a head that had already moved.
`;

if (readFileSync(SUMMARY, "utf8").includes("## Merge 6: a clean main move")) {
  console.log("merge-6 section already present, nothing appended");
  process.exit(0);
}
if (DRY) {
  console.log("DRY RUN, nothing appended\n" + BLOCK);
  process.exit(0);
}
const before = readFileSync(SUMMARY, "utf8");
appendFileSync(SUMMARY, BLOCK.replace(/\n/g, before.includes("\r\n") ? "\r\n" : "\n"));
console.log(`appended merge-6 section head=${short(head)} tree_eq=${treeEq} carry=${verdict} bundle=${diskDigest.slice(0, 8)}`);
