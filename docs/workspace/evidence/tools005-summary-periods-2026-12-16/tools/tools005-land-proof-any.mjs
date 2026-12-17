// Same landing contract as tools005-land-proof.mjs, parameterised so it can prove a second squash without editing
// the instrument that produced the archived land-proof.json for #2486.
//
// A squash makes the gated head a non-ancestor of main, so "is the branch merged" reads false even when the content
// landed. The proof is: landed file set == this branch's delta, every landed blob == the blob the gates ran against,
// and landed tree == `git merge-tree --write-tree main-before branch-tip`. Run against a wrong subject first so a
// `true` cannot be vacuous.
//
// usage: node tools005-land-proof-any.mjs <pr> <branch> <squash-commit> <main-before> <branch-tip> <out-json>
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";

const [pr, branch, squash, mainBefore, tip, out] = process.argv.slice(2);
if (!pr || !branch || !squash || !mainBefore || !tip || !out) {
  throw new Error("need <pr> <branch> <squash-commit> <main-before> <branch-tip> <out-json>");
}
const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const git = (args) => execFileSync("git", ["-C", ROOT, ...args], { encoding: "utf8" });
// --is-ancestor reports through its exit status, never through stdout, so it needs a status reader rather than a
// text comparison (a naive `!== "0"` reads a successful, empty result as false).
const gitOk = (args) => {
  try { execFileSync("git", ["-C", ROOT, ...args], { stdio: "ignore" }); return true; } catch { return false; }
};
const names = (a, b) => git(["diff", "--name-only", a, b]).split(/\r?\n/).filter(Boolean).sort();
const blob = (ref, path) => {
  try { return git(["rev-parse", `${ref}:${path}`]).trim(); } catch { return null; }
};

function prove({ label, landedRef, before, head }) {
  const branchFiles = names(base, head);
  const landedFiles = names(before, landedRef);
  const set = new Set(branchFiles);
  const missing = landedFiles.filter((f) => !set.has(f));
  const extra = branchFiles.filter((f) => !new Set(landedFiles).has(f));
  let identical = 0;
  const differing = [];
  for (const f of branchFiles) {
    if (landedFiles.includes(f) && blob(landedRef, f) === blob(head, f)) identical += 1;
    else differing.push(f);
  }
  const prediction = git(["merge-tree", "--write-tree", before, head]).split(/\r?\n/)[0].trim();
  const tree = git(["rev-parse", `${landedRef}^{tree}`]).trim();
  return {
    label,
    landed_delta_files: landedFiles.length,
    branch_delta_files: branchFiles.length,
    set_equality: missing.length === 0 && extra.length === 0,
    landed_not_in_branch: missing,
    branch_not_landed: extra,
    blob_identical: identical,
    blob_differing: differing,
    merge_tree_oid: prediction,
    landed_tree_oid: tree,
    tree_equality: prediction === tree,
  };
}

const base = git(["merge-base", mainBefore, tip]).trim();
if (!/^[0-9a-f]{40}$/.test(base)) throw new Error(`merge-base(${mainBefore}, ${tip}) is not a commit`);
if (!gitOk(["merge-base", "--is-ancestor", squash, "origin/main"])) {
  throw new Error(`${squash.slice(0, 9)} is not an ancestor of origin/main — nothing landed yet`);
}
const parents = git(["rev-list", "--parents", "-n", "1", squash]).trim().split(/\s+/).slice(1);
const main = prove({ label: "main-before x branch-tip", landedRef: squash, before: mainBefore, head: tip });

const controlHead = git(["rev-parse", `${tip}~1`]).trim();
const control = prove({ label: "control: previous commit on the branch", landedRef: squash, before: mainBefore, head: controlHead });

const stat = git(["diff", "--shortstat", base, tip]).trim();
const num = git(["diff", "--numstat", base, tip]).split(/\r?\n/).filter(Boolean).reduce(
  (acc, line) => {
    const [add, del, path] = line.split("\t");
    if (path) { const area = path.split("/")[0]; acc.areas[area] = (acc.areas[area] || 0) + 1; }
    if (add !== "-") acc.lines["+"] += Number(add);
    if (del !== "-") acc.lines["-"] += Number(del);
    return acc;
  },
  { areas: {}, lines: { "+": 0, "-": 0 } },
);

const outJson = {
  pr: Number(pr),
  branch,
  squash_commit: git(["rev-parse", squash]).trim(),
  squash_parents: parents,
  squash_is_single_parent: parents.length === 1,
  main_before: git(["rev-parse", mainBefore]).trim(),
  branch_tip: git(["rev-parse", tip]).trim(),
  merge_base: base,
  tip_is_ancestor_of_squash: gitOk(["merge-base", "--is-ancestor", tip, squash]),
  shortstat: stat,
  ...main,
  negative_control: control,
  control_verdict:
    control.set_equality === false || control.blob_identical !== main.blob_identical
      ? "control_rejected_as_expected"
      : "CONTROL_INCONCLUSIVE_set_matched_too",
  ...num,
  measured_utc: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
};
if (outJson.control_verdict !== "control_rejected_as_expected") {
  console.log(JSON.stringify(outJson, null, 2));
  throw new Error("negative control did not bite — the comparator proves nothing");
}
writeFileSync(`${ROOT}/${out}`, JSON.stringify(outJson, null, 2) + "\n", "utf8");
console.log(
  `pr=#${pr} squash=${outJson.squash_commit.slice(0, 9)} parents=${outJson.squash_parents.length} landed=${main.landed_delta_files} branch=${main.branch_delta_files} set_equality=${main.set_equality} blob_identical=${main.blob_identical}/${main.branch_delta_files} tree_equality=${main.tree_equality} control=${outJson.control_verdict} -> ${out}`,
);
